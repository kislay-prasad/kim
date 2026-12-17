; Compile-time only. Tauri patches the bundle type before invoking makensis
; and restores the original executable afterwards. Capture the actual input.
!system 'cmd.exe /D /C copy /B /Y "$%KIM_LAUNCHER_INPUT%" "$%KIM_LAUNCHER_REFERENCE%"' = 0
