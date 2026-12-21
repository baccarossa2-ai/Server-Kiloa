# Variabili della "GPU" UAU per tutto il desktop (incluse da kiloa-desktop-start).
# Lavapipe (Vulkan su CPU): il nome del file cambia tra Ubuntu e il runtime Flatpak.
export UAU_ENABLE=1
for f in /usr/share/vulkan/icd.d/lvp_icd.x86_64.json /usr/share/vulkan/icd.d/lvp_icd.json; do
  [ -f "$f" ] && { export VK_ICD_FILENAMES="$f"; break; }
done
export LP_NUM_THREADS=${LP_NUM_THREADS:-2}
export UAU_VRAM_MB=${UAU_VRAM_MB:-768}
