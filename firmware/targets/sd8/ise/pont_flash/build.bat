@echo off
rem Build the read-only flash bridge and convert it to SVF (volatile JTAG loading).
rem Usage (Windows, ISE 14.7): build.bat <folder: pont_flash.v, .ucf, .prj, .xst, impact_svf.txt>
setlocal
if "%ISE_SETTINGS%"=="" set ISE_SETTINGS=C:\Xilinx\14.7\ISE_DS\settings64.bat
call %ISE_SETTINGS% >nul
cd /d %1
set PART=xc3s1400a-ft256-4
xst -ifn pont_flash.xst -ofn pont_flash.syr >xst.log 2>&1 || goto :err
ngdbuild -p %PART% -uc pont_flash.ucf pont_flash.ngc pont_flash.ngd >ngd.log 2>&1 || goto :err
map -p %PART% -w -o pont_flash_map.ncd pont_flash.ngd pont_flash.pcf >map.log 2>&1 || goto :err
par -w pont_flash_map.ncd pont_flash.ncd pont_flash.pcf >par.log 2>&1 || goto :err
rem JTAG loading: start-up on the JTAG clock. This bitstream is not meant for the flash.
bitgen -w -g StartUpClk:JtagClk -g UnusedPin:Pulldown -g Compress pont_flash.ncd pont_flash.bit pont_flash.pcf >bitgen.log 2>&1 || goto :err
impact -batch impact_svf.txt >impact.log 2>&1 || goto :err
if not exist pont_flash.svf goto :err
echo BUILD_OK %1
exit /b 0
:err
echo BUILD_FAILED %1
exit /b 1
