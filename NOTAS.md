# Notas de trabajo - Teleoperacion con gestos

## Estado actual

La practica esta subida a:

```text
https://github.com/cps88-ua/ReconocimientoGestos.git
```

La aplicacion elegida para la Parte 2 es **teleoperacion con gestos** usando el **Yahboom Car**. El nodo ROS 2 `gesture_teleop` procesa una camara, reconoce gestos de la mano con MediaPipe y publica velocidades `geometry_msgs/msg/Twist` en `/cmd_vel`.

## Gestos

| Gesto | Accion |
| --- | --- |
| Mano abierta | Parar |
| Sin mano detectada | Parar |
| Solo indice hacia arriba | Avanzar |
| Solo indice hacia la izquierda | Girar izquierda |
| Solo indice hacia la derecha | Girar derecha |
| Indice hacia abajo | Retroceso, desactivado por defecto |

Para avanzar o girar debe verse **solo el indice extendido**. Si hay varios dedos extendidos, normalmente se interpreta como `stop`.

## Entrar al Docker

Desde el host:

```bash
cd ~/Escritorio/practica_3/practica_3_2526-main
./run.sh
```

Dentro del Docker:

```bash
cd /workspace
source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-select yahboomcar_description yahboomcar_nav gesture_teleop
source install/setup.bash
```

## Simulacion con Yahboom

Terminal 1:

```bash
cd /workspace
source /opt/ros/humble/setup.bash
source install/setup.bash
ros2 launch yahboomcar_description gazebo_launch.py world:=maze_2
```

Esperar a que aparezca:

```text
Subscribed to [/cmd_vel]
```

Terminal 2:

```bash
cd ~/Escritorio/practica_3/practica_3_2526-main
./connect_ros.sh
cd /workspace
source /opt/ros/humble/setup.bash
source install/setup.bash
```

## Camara

La webcam del portatil dentro de VirtualBox dio problemas: aparecia como `/dev/video0`, pero entregaba frames corruptos o incompletos. Se probo OpenCV, FFmpeg, `v4l2-ctl`, `MJPG`, `YUYV`, y varios backends del nodo. La solucion practica fue usar un **iPhone como camara IP**.

Con la app de camara IP en iPhone, la URL que funciono fue:

```text
http://admin:admin@172.27.228.192:8081/video
```

Si la IP cambia, hay que sustituirla por la nueva direccion que muestre la app.

Comprobar que OpenCV puede leer la camara:

```bash
python3 - <<'PY'
import cv2
url = "http://admin:admin@172.27.228.192:8081/video"
cap = cv2.VideoCapture(url)
ok, frame = cap.read()
print("ok:", ok, "shape:", None if frame is None else frame.shape)
PY
```

Debe salir `ok: True`.

## Lanzar gestos en simulacion

```bash
ros2 launch gesture_teleop gesture_teleop.launch.py \
  cmd_vel_topic:=/cmd_vel \
  camera_backend:=url \
  camera_url:=http://admin:admin@172.27.228.192:8081/video \
  gesture_hold_frames:=1 \
  min_detection_confidence:=0.5 \
  min_tracking_confidence:=0.5 \
  linear_speed:=0.25 \
  angular_speed:=0.8
```

Comprobar publicacion:

```bash
ros2 topic echo /cmd_vel
```

Tambien se puede medir frecuencia:

```bash
ros2 topic hz /cmd_vel
```

Debe estar alrededor de `10 Hz`.

## Robot real Yahboom

Conectarse a la WiFi:

```text
Xiaomi Robot
password: turtlebot4
```

Terminal 1, agente en Raspberry:

```bash
ssh pi@192.168.31.212
# password: yahboom
sh start_agent_rpi5.sh
```

Despues pulsar el boton blanco **RESET** del robot.

Terminal 2, bringup del robot:

```bash
ssh pi@192.168.31.212
# password: yahboom
docker ps
docker exec -it <Container ID> /bin/bash
ros2 launch yahboomcar_bringup yahboomcar_bringup_launch.py
```

Si no aparece el contenedor:

```bash
./ros2_humble.sh
```

Terminal 3, comprobar topics desde Docker del portatil:

```bash
cd ~/Escritorio/practica_3/practica_3_2526-main
./run.sh
cd /workspace
source /opt/ros/humble/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=20
ros2 topic list
ros2 topic info /cmd_vel
```

Terminal 4, lanzar gestos al robot real:

```bash
cd ~/Escritorio/practica_3/practica_3_2526-main
./connect_ros.sh
cd /workspace
source /opt/ros/humble/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=20
ros2 launch gesture_teleop gesture_teleop.launch.py \
  cmd_vel_topic:=/cmd_vel \
  camera_backend:=url \
  camera_url:=http://admin:admin@172.27.228.192:8081/video \
  gesture_hold_frames:=1 \
  min_detection_confidence:=0.5 \
  min_tracking_confidence:=0.5 \
  linear_speed:=0.10 \
  angular_speed:=0.35
```

En robot real se usan velocidades mas bajas que en simulacion.

## Seguridad

- Probar primero con el robot levantado o en una zona despejada.
- Mano abierta o quitar la mano de camara debe publicar stop.
- Si algo falla, cortar el nodo con `Ctrl+C`.
- Mantener `enable_reverse:=false` salvo que se quiera probar retroceso con mucho espacio.

## Problemas resueltos

- Imagen Docker antigua sin Gazebo ni MediaPipe: se reconstruyo el `Dockerfile`.
- Incompatibilidad de NumPy 2 con MediaPipe/matplotlib: se fijo `numpy<2`.
- Docker sin webcam: VirtualBox no estaba exponiendo `/dev/video*`.
- Webcam de VirtualBox corrupta: se sustituyo por camara IP con iPhone.
- `/cmd_vel` bloqueado por lectura de camara: se movio la lectura a hilos/fallbacks para que siempre publique stop.
