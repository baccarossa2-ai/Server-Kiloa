# Kiloa Desktop: Ubuntu 24.04 x86_64 con desktop XFCE nel browser (noVNC)
# e la "scheda grafica" UAU (Vulkan su CPU con Mesa Lavapipe, presentata come GPU).
FROM mcr.microsoft.com/devcontainers/base:ubuntu-24.04

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      xvfb x11vnc novnc websockify \
      xfce4 xfce4-terminal xfce4-taskmanager dbus-x11 at-spi2-core \
      mesa-vulkan-drivers vulkan-tools libvulkan1 mesa-utils libgl1-mesa-dri libegl1 \
      flatpak gcc libc6-dev gvfs libglib2.0-bin \
      fonts-dejavu-core fonts-noto-color-emoji xdg-utils pulseaudio \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

# UAU: compilata dal sorgente e registrata come layer Vulkan implicito (attivo con UAU_ENABLE=1)
COPY uau/ /opt/uau/
RUN gcc -O2 -fPIC -shared -o /opt/uau/libVkLayer_UAU.so /opt/uau/uau_vulkan_layer.c \
 && gcc -O2 -fPIC -shared -o /opt/uau/libuau_gl.so /opt/uau/uau_gl_shim.c -ldl \
 && mkdir -p /usr/share/vulkan/implicit_layer.d \
 && printf '%s\n' '{' \
    '  "file_format_version": "1.0.0",' \
    '  "layer": {' \
    '    "name": "VK_LAYER_UAU_software_gpu", "type": "GLOBAL",' \
    '    "library_path": "/opt/uau/libVkLayer_UAU.so",' \
    '    "api_version": "1.4.0", "implementation_version": "1",' \
    '    "description": "UAU: presents CPU software rendering (Lavapipe) as a discrete GPU",' \
    '    "functions": { "vkGetInstanceProcAddr": "vkGetInstanceProcAddr", "vkGetDeviceProcAddr": "vkGetDeviceProcAddr" },' \
    '    "enable_environment": { "UAU_ENABLE": "1" },' \
    '    "disable_environment": { "UAU_DISABLE": "1" }' \
    '  }' \
    '}' > /usr/share/vulkan/implicit_layer.d/VkLayer_UAU.json

COPY bin/ /usr/local/bin/
RUN chmod +x /usr/local/bin/kiloa-*
