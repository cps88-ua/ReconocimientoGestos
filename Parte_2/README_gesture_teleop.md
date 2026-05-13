# Teleoperacion con gestos

## Propuesta

Usaremos el robot real **Yahboom Car** y la camara del portatil para detectar gestos de una mano. El nodo `gesture_teleop` procesa la imagen con OpenCV y MediaPipe, y publica velocidades `geometry_msgs/msg/Twist` en `/cmd_vel`.

## Gestos elegidos

| Gesto | Accion |
| --- | --- |
| Mano abierta | Parar |
| Sin mano detectada | Parar |
| Indice hacia arriba | Avanzar lento |
| Indice hacia la izquierda | Girar a la izquierda |
| Indice hacia la derecha | Girar a la derecha |
| Indice hacia abajo | Retroceder solo si `enable_reverse:=true` |

Por seguridad, el retroceso esta desactivado por defecto.

## Construir el Docker

Desde la raiz del repositorio:

```bash
docker build \
  --build-arg USERNAME=$(id -un) \
  --build-arg USER_UID=$(id -u) \
  --build-arg USER_GID=$(id -g) \
  -t ros_humble:latest .
```

El `Dockerfile` instala ROS 2 Humble, OpenCV, MediaPipe, Gazebo, Cartographer, Nav2 y las dependencias necesarias para esta practica.

MediaPipe se instala fijando `numpy<2`, porque algunas librerias graficas de Ubuntu 22.04 no son compatibles con NumPy 2.x.

## Entrar al contenedor con webcam

```bash
./run.sh
```

El script reenvia automaticamente los dispositivos `/dev/video*` al contenedor y monta este repositorio como `/workspace`. Si hay varias camaras, se puede cambiar el indice con `camera_index:=1`, `camera_index:=2`, etc.

Si al abrir el contenedor aparece un aviso parecido a `/workspace/ros2_ws/install/local_setup.bash: No such file or directory`, no impide usar esta practica. Significa que la imagen tenia una linea antigua en `.bashrc`; basta con seguir los comandos de esta guia desde `/workspace`.

Dentro del contenedor se puede comprobar la camara con:

```bash
v4l2-ctl --list-devices
ls -l /dev/video*
```

Si dentro del Docker no aparece ningun `/dev/video*`, sal del contenedor y compruebalo en Ubuntu, fuera de Docker:

```bash
exit
ls -l /dev/video*
v4l2-ctl --list-devices
lsusb
```

Si tampoco aparece en Ubuntu, el problema no es ROS ni Docker: la camara no esta conectada al sistema. En una maquina virtual con VirtualBox hay que activar la webcam desde el menu de la VM, normalmente en `Dispositivos > Webcams` o mediante un filtro USB en `Configuracion > USB`. Despues de conectarla debe aparecer algun dispositivo `/dev/video0`, `/dev/video1`, etc. en Ubuntu; entonces ya se puede volver a ejecutar `./run.sh`.

## Compilar el paquete

Dentro del contenedor:

```bash
source /opt/ros/humble/setup.bash
cd /workspace
colcon build --symlink-install --packages-select gesture_teleop
source install/setup.bash
```

## Ejecutar solo el nodo de gestos

```bash
ros2 launch gesture_teleop gesture_teleop.launch.py cmd_vel_topic:=/cmd_vel
```

Si la camara no abre en el indice 0, usa el dispositivo que aparezca con `v4l2-ctl --list-devices`, por ejemplo:

```bash
ros2 launch gesture_teleop gesture_teleop.launch.py cmd_vel_topic:=/cmd_vel camera_device:=/dev/video2
```

Si la camara se abre pero no entrega imagen y aparece un `select() timeout`, comprueba primero si V4L2 puede leer frames:

```bash
v4l2-ctl -d /dev/video0 --list-formats-ext
v4l2-ctl -d /dev/video0 --stream-mmap --stream-count=20 --stream-to=/tmp/test.raw
```

Tambien se puede forzar una resolucion/formato mas conservador:

```bash
ros2 launch gesture_teleop gesture_teleop.launch.py cmd_vel_topic:=/cmd_vel camera_device:=/dev/video0 camera_width:=640 camera_height:=480 camera_fps:=30 camera_fourcc:=MJPG
```

Si `MJPG` falla, probar con `camera_fourcc:=YUYV`.

Si `v4l2-ctl` lee frames pero OpenCV sigue mostrando `select() timeout`, usa el backend alternativo por FFmpeg:

```bash
ros2 launch gesture_teleop gesture_teleop.launch.py cmd_vel_topic:=/cmd_vel camera_device:=/dev/video0 camera_width:=640 camera_height:=480 camera_fps:=30 camera_fourcc:=MJPG camera_backend:=ffmpeg
```

Si FFmpeg muestra `No JPEG data found in image`, usa el backend de `v4l2-ctl`. En algunas maquinas virtuales la webcam anuncia `MJPG`, pero los buffers llegan con tamano de YUYV:

```bash
ros2 launch gesture_teleop gesture_teleop.launch.py cmd_vel_topic:=/cmd_vel camera_device:=/dev/video0 camera_width:=640 camera_height:=480 camera_fps:=30 camera_fourcc:=MJPG camera_backend:=v4l2ctl camera_decode:=yuyv
```

Si tampoco entrega frames, usar el backend de captura por fichero, mas lento pero robusto en VirtualBox:

```bash
ros2 launch gesture_teleop gesture_teleop.launch.py cmd_vel_topic:=/cmd_vel camera_device:=/dev/video0 camera_width:=640 camera_height:=480 camera_fps:=30 camera_fourcc:=MJPG camera_backend:=v4l2file camera_decode:=yuyv
```

Si el log muestra `raw frame too small`, cambiar a decodificacion automatica:

```bash
ros2 launch gesture_teleop gesture_teleop.launch.py cmd_vel_topic:=/cmd_vel camera_device:=/dev/video0 camera_width:=640 camera_height:=480 camera_fps:=30 camera_fourcc:=MJPG camera_backend:=v4l2file camera_decode:=auto
```

Si la webcam de VirtualBox entrega frames corruptos, una alternativa practica es usar una camara IP/MJPEG, por ejemplo un movil en la misma red con una app tipo IP Webcam. Con una URL de video:

```bash
ros2 launch gesture_teleop gesture_teleop.launch.py cmd_vel_topic:=/cmd_vel camera_backend:=url camera_url:=http://IP_DEL_MOVIL:8080/video
```

Si la ventana de OpenCV da problemas:

```bash
ros2 launch gesture_teleop gesture_teleop.launch.py cmd_vel_topic:=/cmd_vel show_image:=false
```

Si aparece un error de NumPy 2.x al importar MediaPipe, dentro del contenedor se puede corregir temporalmente con:

```bash
sudo python3 -m pip install --no-cache-dir --force-reinstall "numpy<2"
```

La solucion permanente es reconstruir la imagen Docker desde este `Dockerfile`.

## Prueba en simulacion con Yahboom

Terminal 1:

```bash
./run.sh
source /opt/ros/humble/setup.bash
cd /workspace
colcon build --symlink-install --packages-select yahboomcar_description yahboomcar_nav gesture_teleop
source install/setup.bash
ros2 launch yahboomcar_description gazebo_launch.py world:=maze_2
```

Terminal 2:

```bash
./connect_ros.sh
source /opt/ros/humble/setup.bash
cd /workspace
source install/setup.bash
ros2 launch gesture_teleop gesture_teleop.launch.py cmd_vel_topic:=/cmd_vel
```

## Prueba con el robot real

En la Raspberry del Yahboom:

```bash
ssh pi@192.168.31.212
sh start_agent_rpi5.sh
```

Pulsar el boton **RESET** del robot.

En otra terminal SSH del robot:

```bash
ssh pi@192.168.31.212
docker ps
docker exec -it <Container ID> /bin/bash
ros2 launch yahboomcar_bringup yahboomcar_bringup_launch.py
```

En el portatil, dentro del Docker de la practica:

```bash
source /opt/ros/humble/setup.bash
cd /workspace
source install/setup.bash
export ROS_DOMAIN_ID=20
ros2 topic list
ros2 launch gesture_teleop gesture_teleop.launch.py cmd_vel_topic:=/cmd_vel enable_reverse:=false
```

Antes de mover el robot, conviene dejarlo en una zona despejada y probar que el gesto de mano abierta lo detiene de forma inmediata.
