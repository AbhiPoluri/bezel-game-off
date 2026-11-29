#!/bin/zsh
# Run Blender headless only when no other Blender is running (two at once ran the GPU out of memory).
while pgrep -f "Blender.app/Contents/MacOS/Blender" > /dev/null; do sleep 5; done
exec /Applications/Blender.app/Contents/MacOS/Blender -b -P "$@"
