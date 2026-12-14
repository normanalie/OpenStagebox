"""JTAG access to the SD8 FPGA through OpenOCD, shared by the diagnostic tools.

Adapter: FT232R on header X4 (1 TDI, 2 TDO, 3 TCK, 4 TMS, 5 ground), 3.3 V levels.
"""
import subprocess

IDCODE = 0x22230093
IR_USER1, IR_USER2, IR_JPROGRAM, IR_BYPASS = 0x02, 0x03, 0x0B, 0x3F
ADAPTER = ('adapter driver ft232r', 'ft232r vid_pid 0x0403 0x6001', 'ft232r tck_num RTS', 'ft232r tms_num CTS',
           'ft232r tdi_num TXD', 'ft232r tdo_num RXD', 'ft232r trst_num RI', 'ft232r srst_num DSR')


def command(tcl, speed=100, init='init'):
    """OpenOCD command line that runs the given commands, then quits."""
    script = [*ADAPTER, f'adapter speed {speed}', 'transport select jtag', 'reset_config none',
              f'jtag newtap xc3s tap -irlen 6 -expected-id {IDCODE:#010x}', init, *tcl, 'shutdown']
    return ['openocd'] + [a for c in script for a in ('-c', c)]


def run(tcl, speed=100, init='init'):
    """(output, success) of the commands."""
    out = subprocess.run(command(tcl, speed, init), capture_output=True, text=True)
    text = out.stdout + out.stderr
    return text, out.returncode == 0 and 'Error' not in text
