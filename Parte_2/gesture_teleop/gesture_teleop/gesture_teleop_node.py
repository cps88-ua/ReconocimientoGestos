import math
import glob
import os
import subprocess
import threading
import time
from collections import Counter, deque
from dataclasses import dataclass

try:
    import numpy as np
    np_import_error = None
except Exception as error:  # pragma: no cover - reported at runtime in the ROS node
    np = None
    np_import_error = error

try:
    import cv2
    cv2_import_error = None
except Exception as error:  # pragma: no cover - reported at runtime in the ROS node
    cv2 = None
    cv2_import_error = error

try:
    import mediapipe as mp
    mp_import_error = None
except Exception as error:  # pragma: no cover - reported at runtime in the ROS node
    mp = None
    mp_import_error = error

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node


STOP = 'stop'
FORWARD = 'forward'
BACKWARD = 'backward'
LEFT = 'left'
RIGHT = 'right'
UNKNOWN = 'unknown'


@dataclass(frozen=True)
class GestureCommand:
    name: str
    linear_x: float = 0.0
    angular_z: float = 0.0


class FFmpegCamera:
    def __init__(self, device, width, height, fps, fourcc):
        self.device = device
        self.width = width
        self.height = height
        self.frame_size = width * height * 3
        self.process = subprocess.Popen(
            [
                'ffmpeg',
                '-hide_banner',
                '-loglevel',
                'error',
                '-fflags',
                'nobuffer',
                '-flags',
                'low_delay',
                '-f',
                'v4l2',
                '-framerate',
                str(int(round(fps))),
                '-video_size',
                f'{width}x{height}',
                '-input_format',
                self.ffmpeg_input_format(fourcc),
                '-i',
                device,
                '-an',
                '-pix_fmt',
                'bgr24',
                '-f',
                'rawvideo',
                'pipe:1',
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=self.frame_size * 2,
        )
        self.lock = threading.Lock()
        self.stderr_lock = threading.Lock()
        self.stderr_lines = deque(maxlen=10)
        self.latest_frame = None
        self.frame_id = 0
        self.last_read_frame_id = 0
        self.running = True
        self.thread = threading.Thread(target=self.read_loop, daemon=True)
        self.stderr_thread = threading.Thread(target=self.stderr_loop, daemon=True)
        self.thread.start()
        self.stderr_thread.start()

    def isOpened(self):
        return self.process.poll() is None

    def read(self):
        with self.lock:
            if self.latest_frame is None or self.frame_id == self.last_read_frame_id:
                return False, None
            self.last_read_frame_id = self.frame_id
            frame = self.latest_frame.copy()
        return True, frame

    def read_loop(self):
        while self.running and self.process.poll() is None:
            data = self.read_exact(self.frame_size)
            if data is None:
                break
            frame = np.frombuffer(data, dtype=np.uint8).reshape((self.height, self.width, 3)).copy()
            with self.lock:
                self.latest_frame = frame
                self.frame_id += 1

    def read_exact(self, size):
        if self.process.stdout is None:
            return None
        chunks = []
        remaining = size
        while self.running and remaining > 0:
            chunk = self.process.stdout.read(remaining)
            if not chunk:
                return None
            chunks.append(chunk)
            remaining -= len(chunk)
        if not self.running:
            return None
        return b''.join(chunks)

    def stderr_loop(self):
        if self.process.stderr is None:
            return
        while self.running:
            line = self.process.stderr.readline()
            if not line:
                break
            with self.stderr_lock:
                self.stderr_lines.append(line.decode(errors='replace').strip())

    def diagnostics(self):
        with self.stderr_lock:
            return ' | '.join(self.stderr_lines)

    def release(self):
        self.running = False
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if self.thread.is_alive():
            self.thread.join(timeout=1.0)
        if self.stderr_thread.is_alive():
            self.stderr_thread.join(timeout=1.0)

    @staticmethod
    def ffmpeg_input_format(fourcc):
        formats = {
            'MJPG': 'mjpeg',
            'MJPEG': 'mjpeg',
            'YUYV': 'yuyv422',
            'YUY2': 'yuyv422',
        }
        return formats.get(fourcc.upper(), 'mjpeg')


class V4L2CtlCamera:
    def __init__(self, device, width, height, fourcc, decode_format):
        self.device = device
        self.width = width
        self.height = height
        self.decode_format = decode_format.lower()
        self.frame_size = self.frame_size_for_decode()
        self.process = subprocess.Popen(
            [
                'v4l2-ctl',
                '-d',
                device,
                f'--set-fmt-video=width={width},height={height},pixelformat={fourcc}',
                '--stream-mmap',
                '--stream-to=/dev/stdout',
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=self.frame_size * 2,
        )
        self.lock = threading.Lock()
        self.stderr_lock = threading.Lock()
        self.stderr_lines = deque(maxlen=10)
        self.latest_frame = None
        self.frame_id = 0
        self.last_read_frame_id = 0
        self.running = True
        self.thread = threading.Thread(target=self.read_loop, daemon=True)
        self.stderr_thread = threading.Thread(target=self.stderr_loop, daemon=True)
        self.thread.start()
        self.stderr_thread.start()

    def isOpened(self):
        return self.process.poll() is None

    def read(self):
        with self.lock:
            if self.latest_frame is None or self.frame_id == self.last_read_frame_id:
                return False, None
            self.last_read_frame_id = self.frame_id
            frame = self.latest_frame.copy()
        return True, frame

    def read_loop(self):
        while self.running and self.process.poll() is None:
            data = self.read_exact(self.frame_size)
            if data is None:
                break
            frame = self.decode_frame(data)
            with self.lock:
                self.latest_frame = frame
                self.frame_id += 1

    def read_exact(self, size):
        if self.process.stdout is None:
            return None
        chunks = []
        remaining = size
        while self.running and remaining > 0:
            chunk = self.process.stdout.read(remaining)
            if not chunk:
                return None
            chunks.append(chunk)
            remaining -= len(chunk)
        if not self.running:
            return None
        return b''.join(chunks)

    def decode_frame(self, data):
        if self.decode_format == 'yuyv':
            raw = np.frombuffer(data, dtype=np.uint8).reshape((self.height, self.width, 2))
            return cv2.cvtColor(raw, cv2.COLOR_YUV2BGR_YUY2)
        if self.decode_format == 'bgr':
            return np.frombuffer(data, dtype=np.uint8).reshape((self.height, self.width, 3)).copy()
        raise RuntimeError(f'Unsupported camera_decode: {self.decode_format}')

    def frame_size_for_decode(self):
        if self.decode_format == 'yuyv':
            return self.width * self.height * 2
        if self.decode_format == 'bgr':
            return self.width * self.height * 3
        raise RuntimeError(f'Unsupported camera_decode: {self.decode_format}')

    def stderr_loop(self):
        if self.process.stderr is None:
            return
        while self.running:
            line = self.process.stderr.readline()
            if not line:
                break
            with self.stderr_lock:
                self.stderr_lines.append(line.decode(errors='replace').strip())

    def diagnostics(self):
        with self.stderr_lock:
            return ' | '.join(self.stderr_lines)

    def release(self):
        self.running = False
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if self.thread.is_alive():
            self.thread.join(timeout=1.0)
        if self.stderr_thread.is_alive():
            self.stderr_thread.join(timeout=1.0)


class V4L2FileCamera:
    def __init__(self, device, width, height, fourcc, decode_format):
        self.device = device
        self.width = width
        self.height = height
        self.fourcc = fourcc
        self.decode_format = decode_format.lower()
        self.frame_size = self.frame_size_for_decode()
        self.path = f'/tmp/gesture_teleop_frame_{os.getpid()}.raw'
        self.lock = threading.Lock()
        self.stderr_lock = threading.Lock()
        self.stderr_lines = deque(maxlen=10)
        self.latest_frame = None
        self.frame_id = 0
        self.last_read_frame_id = 0
        self.running = True
        self.thread = threading.Thread(target=self.capture_loop, daemon=True)
        self.thread.start()

    def isOpened(self):
        return os.path.exists(self.device)

    def read(self):
        with self.lock:
            if self.latest_frame is None or self.frame_id == self.last_read_frame_id:
                return False, None
            self.last_read_frame_id = self.frame_id
            frame = self.latest_frame.copy()
        return True, frame

    def capture_loop(self):
        while self.running:
            try:
                self.capture_once()
            except Exception as error:
                with self.stderr_lock:
                    self.stderr_lines.append(str(error))
            time.sleep(0.02)

    def capture_once(self):
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        command = [
            'v4l2-ctl',
            '-d',
            self.device,
            f'--set-fmt-video=width={self.width},height={self.height},pixelformat={self.fourcc}',
            '--stream-mmap',
            '--stream-count=1',
            f'--stream-to={self.path}',
        ]
        try:
            result = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=5.0,
                check=False,
            )
            stderr = result.stderr.decode(errors='replace').strip()
            if stderr:
                with self.stderr_lock:
                    self.stderr_lines.append(stderr)
        except subprocess.TimeoutExpired:
            with self.stderr_lock:
                self.stderr_lines.append('v4l2-ctl timed out; trying partial frame file')
        if not os.path.exists(self.path) or os.path.getsize(self.path) == 0:
            return
        with open(self.path, 'rb') as frame_file:
            data = frame_file.read()
        frame = self.decode_frame(data)
        if frame is None:
            return
        with self.lock:
            self.latest_frame = frame
            self.frame_id += 1

    def decode_frame(self, data):
        if self.decode_format in ('auto', 'jpeg', 'mjpg', 'mjpeg'):
            image = self.decode_jpeg(data)
            if image is not None:
                return image
            if self.decode_format != 'auto':
                with self.stderr_lock:
                    self.stderr_lines.append('cv2.imdecode could not decode MJPG frame')
                return None
        if self.decode_format == 'yuyv':
            if len(data) < self.frame_size:
                image = self.decode_jpeg(data)
                if image is not None:
                    return image
                with self.stderr_lock:
                    self.stderr_lines.append(f'raw frame too small: {len(data)} < {self.frame_size}')
                return None
            raw = np.frombuffer(data[:self.frame_size], dtype=np.uint8).reshape((self.height, self.width, 2))
            return cv2.cvtColor(raw, cv2.COLOR_YUV2BGR_YUY2)
        if self.decode_format == 'bgr':
            if len(data) < self.frame_size:
                with self.stderr_lock:
                    self.stderr_lines.append(f'raw frame too small: {len(data)} < {self.frame_size}')
                return None
            return np.frombuffer(data[:self.frame_size], dtype=np.uint8).reshape(
                (self.height, self.width, 3)
            ).copy()
        if self.decode_format == 'auto':
            yuyv_size = self.width * self.height * 2
            if len(data) >= yuyv_size:
                raw = np.frombuffer(data[:yuyv_size], dtype=np.uint8).reshape((self.height, self.width, 2))
                return cv2.cvtColor(raw, cv2.COLOR_YUV2BGR_YUY2)
            with self.stderr_lock:
                self.stderr_lines.append(f'auto decode failed for frame size {len(data)}')
            return None
        raise RuntimeError(f'Unsupported camera_decode: {self.decode_format}')

    def decode_jpeg(self, data):
        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is not None:
            return image

        start = data.find(b'\xff\xd8')
        if start == -1:
            return None
        end = data.find(b'\xff\xd9', start + 2)
        if end != -1:
            candidate = data[start:end + 2]
        else:
            candidate = data[start:]
        return cv2.imdecode(np.frombuffer(candidate, dtype=np.uint8), cv2.IMREAD_COLOR)

    def frame_size_for_decode(self):
        if self.decode_format == 'auto':
            return 0
        if self.decode_format == 'yuyv':
            return self.width * self.height * 2
        if self.decode_format == 'bgr':
            return self.width * self.height * 3
        if self.decode_format in ('jpeg', 'mjpg', 'mjpeg'):
            return 0
        raise RuntimeError(f'Unsupported camera_decode: {self.decode_format}')

    def diagnostics(self):
        with self.stderr_lock:
            return ' | '.join(self.stderr_lines)

    def release(self):
        self.running = False
        if self.thread.is_alive():
            self.thread.join(timeout=1.0)
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass


class GestureTeleopNode(Node):
    def __init__(self):
        super().__init__('gesture_teleop')

        if cv2 is None:
            raise RuntimeError(
                f'OpenCV could not be imported: {cv2_import_error}. Rebuild the Docker image from Dockerfile.'
            )
        if mp is None:
            raise RuntimeError(
                f'MediaPipe could not be imported: {mp_import_error}. '
                'Check NumPy/MediaPipe versions or rebuild the Docker image from Dockerfile.'
            )

        self.declare_parameter('cmd_vel_topic', '/cmd_vel')
        self.declare_parameter('camera_index', 0)
        self.declare_parameter('camera_device', '')
        self.declare_parameter('camera_width', 640)
        self.declare_parameter('camera_height', 480)
        self.declare_parameter('camera_fps', 30.0)
        self.declare_parameter('camera_fourcc', 'MJPG')
        self.declare_parameter('camera_backend', 'opencv')
        self.declare_parameter('camera_decode', 'auto')
        self.declare_parameter('camera_url', '')
        self.declare_parameter('show_image', True)
        self.declare_parameter('mirror_image', True)
        self.declare_parameter('linear_speed', 0.12)
        self.declare_parameter('turn_linear_speed', 0.08)
        self.declare_parameter('reverse_speed', 0.06)
        self.declare_parameter('angular_speed', 0.45)
        self.declare_parameter('enable_reverse', False)
        self.declare_parameter('publish_rate', 10.0)
        self.declare_parameter('detection_timeout', 0.5)
        self.declare_parameter('gesture_hold_frames', 3)
        self.declare_parameter('min_detection_confidence', 0.7)
        self.declare_parameter('min_tracking_confidence', 0.6)

        self.cmd_vel_topic = self.get_parameter('cmd_vel_topic').value
        self.camera_index = int(self.get_parameter('camera_index').value)
        self.camera_device = str(self.get_parameter('camera_device').value).strip()
        self.camera_width = int(self.get_parameter('camera_width').value)
        self.camera_height = int(self.get_parameter('camera_height').value)
        self.camera_fps = float(self.get_parameter('camera_fps').value)
        self.camera_fourcc = str(self.get_parameter('camera_fourcc').value).strip().upper()
        self.camera_backend = str(self.get_parameter('camera_backend').value).strip().lower()
        self.camera_decode = str(self.get_parameter('camera_decode').value).strip().lower()
        self.camera_url = str(self.get_parameter('camera_url').value).strip()
        self.show_image = self.get_bool_parameter('show_image')
        self.mirror_image = self.get_bool_parameter('mirror_image')
        self.linear_speed = float(self.get_parameter('linear_speed').value)
        self.turn_linear_speed = float(self.get_parameter('turn_linear_speed').value)
        self.reverse_speed = float(self.get_parameter('reverse_speed').value)
        self.angular_speed = float(self.get_parameter('angular_speed').value)
        self.enable_reverse = self.get_bool_parameter('enable_reverse')
        self.detection_timeout = float(self.get_parameter('detection_timeout').value)
        self.gesture_hold_frames = max(1, int(self.get_parameter('gesture_hold_frames').value))
        publish_rate = max(1.0, float(self.get_parameter('publish_rate').value))

        self.publisher = self.create_publisher(Twist, self.cmd_vel_topic, 10)
        camera_source = self.camera_url or self.camera_device or self.camera_index
        self.cap = self.open_camera(camera_source)
        if not self.cap.isOpened():
            available_devices = ', '.join(sorted(glob.glob('/dev/video*'))) or 'none'
            raise RuntimeError(
                f'Cannot open camera source {camera_source!r}. '
                f'Devices visible inside Docker: {available_devices}. '
                'Check Docker webcam access or try camera_device:=/dev/videoN.'
            )

        self.mp_hands = mp.solutions.hands
        self.mp_drawing = mp.solutions.drawing_utils
        self.hands = self.mp_hands.Hands(
            max_num_hands=1,
            min_detection_confidence=float(self.get_parameter('min_detection_confidence').value),
            min_tracking_confidence=float(self.get_parameter('min_tracking_confidence').value),
        )

        self.last_detection_time = 0.0
        self.last_command = GestureCommand(STOP)
        self.last_camera_warning_time = 0.0
        self.gesture_history = deque(maxlen=self.gesture_hold_frames)
        self.timer = self.create_timer(1.0 / publish_rate, self.on_timer)

        self.get_logger().info(
            f'Gesture teleop ready: camera={camera_source}, topic={self.cmd_vel_topic}, '
            f'size={self.camera_width}x{self.camera_height}, fps={self.camera_fps}, '
            f'fourcc={self.camera_fourcc or "default"}, backend={self.camera_backend}, '
            f'decode={self.camera_decode}, reverse_enabled={self.enable_reverse}'
        )

    def on_timer(self):
        ok, frame = self.cap.read()
        if not ok:
            self.publish_command(GestureCommand(STOP))
            now = time.monotonic()
            if now - self.last_camera_warning_time > 2.0:
                diagnostics = ''
                if hasattr(self.cap, 'diagnostics'):
                    diagnostics = self.cap.diagnostics()
                if diagnostics:
                    self.get_logger().warning(
                        f'Could not read a new webcam frame; publishing stop. Camera backend says: {diagnostics}'
                    )
                else:
                    self.get_logger().warning('Could not read a new webcam frame; publishing stop.')
                self.last_camera_warning_time = now
            return

        if self.mirror_image:
            frame = cv2.flip(frame, 1)

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = self.hands.process(rgb_frame)
        gesture = UNKNOWN
        hand_detected = False

        if result.multi_hand_landmarks:
            hand_detected = True
            hand_landmarks = result.multi_hand_landmarks[0]
            gesture = self.classify_gesture(hand_landmarks.landmark)
            self.last_detection_time = time.monotonic()
            if self.show_image:
                self.mp_drawing.draw_landmarks(
                    frame,
                    hand_landmarks,
                    self.mp_hands.HAND_CONNECTIONS,
                )

        if not hand_detected or gesture in (STOP, UNKNOWN):
            self.gesture_history.clear()
            command = GestureCommand(STOP)
        else:
            command = self.command_from_gesture(self.stable_gesture(gesture))

        if time.monotonic() - self.last_detection_time > self.detection_timeout:
            command = GestureCommand(STOP)

        self.publish_command(command)
        self.last_command = command

        if self.show_image:
            self.draw_status(frame, gesture, command)
            cv2.imshow('gesture_teleop', frame)
            cv2.waitKey(1)

    def stable_gesture(self, gesture):
        self.gesture_history.append(gesture)
        if len(self.gesture_history) < self.gesture_hold_frames:
            return STOP

        gesture_counts = Counter(self.gesture_history)
        stable, count = gesture_counts.most_common(1)[0]
        if count < self.gesture_hold_frames:
            return STOP
        return stable

    def get_bool_parameter(self, name):
        value = self.get_parameter(name).value
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ('1', 'true', 'yes', 'on')

    def configure_camera(self):
        if self.camera_fourcc:
            fourcc = cv2.VideoWriter_fourcc(*self.camera_fourcc[:4])
            self.cap.set(cv2.CAP_PROP_FOURCC, fourcc)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.camera_width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.camera_height)
        self.cap.set(cv2.CAP_PROP_FPS, self.camera_fps)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    def open_camera(self, camera_source):
        if self.camera_backend in ('url', 'opencv_url'):
            if not self.camera_url:
                raise RuntimeError('camera_backend:=url requires camera_url:=http://...')
            return cv2.VideoCapture(self.camera_url)

        if self.camera_backend == 'ffmpeg':
            if np is None:
                raise RuntimeError(f'NumPy could not be imported: {np_import_error}.')
            if not self.camera_device:
                raise RuntimeError('camera_backend:=ffmpeg requires camera_device:=/dev/videoN.')
            return FFmpegCamera(
                self.camera_device,
                self.camera_width,
                self.camera_height,
                self.camera_fps,
                self.camera_fourcc,
            )
        if self.camera_backend == 'v4l2ctl':
            if np is None:
                raise RuntimeError(f'NumPy could not be imported: {np_import_error}.')
            if not self.camera_device:
                raise RuntimeError('camera_backend:=v4l2ctl requires camera_device:=/dev/videoN.')
            return V4L2CtlCamera(
                self.camera_device,
                self.camera_width,
                self.camera_height,
                self.camera_fourcc,
                self.camera_decode,
            )
        if self.camera_backend == 'v4l2file':
            if np is None:
                raise RuntimeError(f'NumPy could not be imported: {np_import_error}.')
            if not self.camera_device:
                raise RuntimeError('camera_backend:=v4l2file requires camera_device:=/dev/videoN.')
            return V4L2FileCamera(
                self.camera_device,
                self.camera_width,
                self.camera_height,
                self.camera_fourcc,
                self.camera_decode,
            )

        if isinstance(camera_source, str) and camera_source.startswith(('http://', 'https://', 'rtsp://')):
            cap = cv2.VideoCapture(camera_source)
        else:
            cap = cv2.VideoCapture(camera_source, cv2.CAP_V4L2)
        if cap.isOpened():
            self.cap = cap
            self.configure_camera()
        return cap

    def classify_gesture(self, landmarks):
        extended = {
            'thumb': self.is_extended(landmarks, 2, 3, 4, threshold_degrees=145.0),
            'index': self.is_extended(landmarks, 5, 6, 8),
            'middle': self.is_extended(landmarks, 9, 10, 12),
            'ring': self.is_extended(landmarks, 13, 14, 16),
            'pinky': self.is_extended(landmarks, 17, 18, 20),
        }
        four_fingers = [extended['index'], extended['middle'], extended['ring'], extended['pinky']]

        if all(four_fingers):
            return STOP

        if extended['index'] and not any([extended['middle'], extended['ring'], extended['pinky']]):
            wrist = landmarks[0]
            index_tip = landmarks[8]
            dx = index_tip.x - wrist.x
            dy = index_tip.y - wrist.y

            if abs(dx) > abs(dy) * 1.2:
                return LEFT if dx < 0 else RIGHT
            if dy < 0:
                return FORWARD
            return BACKWARD

        return STOP

    def is_extended(self, landmarks, mcp_index, pip_index, tip_index, threshold_degrees=155.0):
        mcp = landmarks[mcp_index]
        pip = landmarks[pip_index]
        tip = landmarks[tip_index]
        angle = self.angle_degrees(mcp, pip, tip)
        return angle >= threshold_degrees

    @staticmethod
    def angle_degrees(a, b, c):
        ba = (a.x - b.x, a.y - b.y, a.z - b.z)
        bc = (c.x - b.x, c.y - b.y, c.z - b.z)
        dot = sum(left * right for left, right in zip(ba, bc))
        norm_ba = math.sqrt(sum(value * value for value in ba))
        norm_bc = math.sqrt(sum(value * value for value in bc))
        if norm_ba == 0.0 or norm_bc == 0.0:
            return 0.0
        cosine = max(-1.0, min(1.0, dot / (norm_ba * norm_bc)))
        return math.degrees(math.acos(cosine))

    def command_from_gesture(self, gesture):
        if gesture == FORWARD:
            return GestureCommand(FORWARD, linear_x=self.linear_speed)
        if gesture == BACKWARD and self.enable_reverse:
            return GestureCommand(BACKWARD, linear_x=-self.reverse_speed)
        if gesture == LEFT:
            return GestureCommand(LEFT, linear_x=self.turn_linear_speed, angular_z=self.angular_speed)
        if gesture == RIGHT:
            return GestureCommand(RIGHT, linear_x=self.turn_linear_speed, angular_z=-self.angular_speed)
        return GestureCommand(STOP)

    def publish_command(self, command):
        twist = Twist()
        twist.linear.x = command.linear_x
        twist.angular.z = command.angular_z
        if rclpy.ok():
            self.publisher.publish(twist)

    def draw_status(self, frame, raw_gesture, command):
        label = f'gesture={raw_gesture} cmd={command.name}'
        color = (0, 180, 0) if command.name != STOP else (0, 0, 255)
        cv2.rectangle(frame, (0, 0), (frame.shape[1], 42), (30, 30, 30), -1)
        cv2.putText(
            frame,
            label,
            (12, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            color,
            2,
            cv2.LINE_AA,
        )

    def destroy_node(self):
        if rclpy.ok():
            self.publish_command(GestureCommand(STOP))
        if hasattr(self, 'hands'):
            self.hands.close()
        if hasattr(self, 'cap'):
            self.cap.release()
        if cv2 is not None:
            cv2.destroyAllWindows()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = GestureTeleopNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
