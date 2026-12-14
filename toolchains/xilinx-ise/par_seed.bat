@echo off
rem par_seed.bat <source folder, after MAP> <cost table 1..100>: PAR + BitGen in <source>_t<n>
rem Place and route again with another cost table, without a new synthesis.
setlocal
if "%ISE_SETTINGS%"=="" set ISE_SETTINGS=C:\Xilinx\14.7\ISE_DS\settings64.bat
call %ISE_SETTINGS% >nul
set D=%1_t%2
if not exist %D% mkdir %D%
copy /y %1\top_map.ncd %D%\ >nul
copy /y %1\top.pcf %D%\ >nul
cd /d %D%
par -w -t %2 top_map.ncd top.ncd top.pcf >par.log 2>&1 || goto :err
bitgen -w -g ConfigRate:25 -g DriveDone:Yes -g Compress -g UnusedPin:Pulldown top.ncd top.bit top.pcf >bitgen.log 2>&1 || goto :err
echo SEED_OK %D%
exit /b 0
:err
echo SEED_FAILED %D%
exit /b 1
