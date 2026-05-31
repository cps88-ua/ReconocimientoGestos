from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('cmd_vel_topic', default_value='/cmd_vel'),
        DeclareLaunchArgument('camera_index', default_value='0'),
        DeclareLaunchArgument('camera_device', default_value=''),
        DeclareLaunchArgument('camera_width', default_value='640'),
        DeclareLaunchArgument('camera_height', default_value='480'),
        DeclareLaunchArgument('camera_fps', default_value='30.0'),
        DeclareLaunchArgument('camera_fourcc', default_value='MJPG'),
        DeclareLaunchArgument('camera_backend', default_value='opencv'),
        DeclareLaunchArgument('camera_decode', default_value='auto'),
        DeclareLaunchArgument('camera_url', default_value=''),
        DeclareLaunchArgument('show_image', default_value='true'),
        DeclareLaunchArgument('linear_speed', default_value='0.12'),
        DeclareLaunchArgument('turn_linear_speed', default_value='0.08'),
        DeclareLaunchArgument('reverse_speed', default_value='0.06'),
        DeclareLaunchArgument('angular_speed', default_value='0.45'),
        DeclareLaunchArgument('enable_reverse', default_value='false'),
        DeclareLaunchArgument('publish_rate', default_value='10.0'),
        DeclareLaunchArgument('gesture_hold_frames', default_value='3'),
        DeclareLaunchArgument('min_detection_confidence', default_value='0.7'),
        DeclareLaunchArgument('min_tracking_confidence', default_value='0.6'),
        Node(
            package='gesture_teleop',
            executable='gesture_teleop',
            name='gesture_teleop',
            output='screen',
            parameters=[{
                'cmd_vel_topic': LaunchConfiguration('cmd_vel_topic'),
                'camera_index': LaunchConfiguration('camera_index'),
                'camera_device': LaunchConfiguration('camera_device'),
                'camera_width': LaunchConfiguration('camera_width'),
                'camera_height': LaunchConfiguration('camera_height'),
                'camera_fps': LaunchConfiguration('camera_fps'),
                'camera_fourcc': LaunchConfiguration('camera_fourcc'),
                'camera_backend': LaunchConfiguration('camera_backend'),
                'camera_decode': LaunchConfiguration('camera_decode'),
                'camera_url': LaunchConfiguration('camera_url'),
                'show_image': LaunchConfiguration('show_image'),
                'linear_speed': LaunchConfiguration('linear_speed'),
                'turn_linear_speed': LaunchConfiguration('turn_linear_speed'),
                'reverse_speed': LaunchConfiguration('reverse_speed'),
                'angular_speed': LaunchConfiguration('angular_speed'),
                'enable_reverse': LaunchConfiguration('enable_reverse'),
                'publish_rate': LaunchConfiguration('publish_rate'),
                'gesture_hold_frames': LaunchConfiguration('gesture_hold_frames'),
                'min_detection_confidence': LaunchConfiguration('min_detection_confidence'),
                'min_tracking_confidence': LaunchConfiguration('min_tracking_confidence'),
            }],
        ),
    ])
