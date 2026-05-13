#!/bin/bash
# --rm -> will delete the container once it is stopped
# -it -> interactive tty terminal
# -v -> mount X11 socket for GUI applications
# -v -> mount local ./src directory to /home/ros-foxy/src in the container
# -e -> environment: set DISPLAY variable for X11 forwarding
# --network -> host: use the host's network stack
# --name -> ros: name the container 'ros'
# image -> run the 'my_ros_foxy' image

export containerName=ros_humble
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

VIDEO_ARGS=()
for video_device in /dev/video*; do
        if [ -e "$video_device" ]; then
                VIDEO_ARGS+=("--device=${video_device}:${video_device}")
        fi
done

VIDEO_GID=$(getent group video | cut -d: -f3)
if [ -n "$VIDEO_GID" ]; then
        VIDEO_ARGS+=("--group-add" "$VIDEO_GID")
fi

if [ ${#VIDEO_ARGS[@]} -eq 0 ]; then
        echo "Aviso: no se ha encontrado /dev/video*. La teleoperacion por gestos no vera la webcam."
        echo "Comprueba en el host/VM: ls -l /dev/video* && v4l2-ctl --list-devices"
        echo "Si usas VirtualBox, conecta la webcam a la maquina virtual antes de ejecutar este script."
fi

YAHBOOM_WS_ARGS=()
if [ -d "$SCRIPT_DIR/yahboomcar_ws" ]; then
        YAHBOOM_WS_ARGS=("--volume=$SCRIPT_DIR/yahboomcar_ws:/root/yahboomcar_ws")
fi

sleep 3 && \
        xhost +local:`docker inspect --format='{{ .Config.Hostname }}' $containerName` >/dev/null 2>&1 &

docker run --rm -it -e DISPLAY=${DISPLAY} -e QT_X11_NO_MITSHM=1 \
        "${VIDEO_ARGS[@]}" \
        -v /tmp/.X11-unix:/tmp/.X11-unix:rw --network host \
        --workdir="/workspace" \
        --volume="$SCRIPT_DIR:/workspace:rw" -e "TERM=xterm-256color" \
        "${YAHBOOM_WS_ARGS[@]}" \
        --name $containerName \
        ros_humble:latest bash

# docker run --rm -it \
#     --gpus all \
#     --runtime=nvidia \
#     -e DISPLAY=$DISPLAY \
#     -e NVIDIA_VISIBLE_DEVICES=all \
#     -e NVIDIA_DRIVER_CAPABILITIES=all \
#     -e __GLX_VENDOR_LIBRARY_NAME=nvidia \
#     -v /tmp/.X11-unix:/tmp/.X11-unix \
#     -v /dev/dri:/dev/dri \
#     --network host \
#     --workdir="/workspace" \
#     --volume="$PWD:/workspace:rw" \
#     --name $containerName \
#     ros_humble:latest bash
