# SD8 revision A: FPGA pinout

Device: XC3S1400A-4FT256. The authority for the balls used by OpenStagebox is the constraints file
[`sd8.ucf`](../../../../firmware/targets/sd8/constraints/sd8.ucf). Labels are defined in the [hardware
overview](index.md). Here **Verified** means that the ball was probed, or that the running gateware depends on it and
the function works.

All I/O is LVCMOS33. Outputs use 6 mA drive and slow slew. Undeclared balls become inputs with a pull-down. Directions
are those of the OpenStagebox gateware.

## Used by OpenStagebox

### Clock and audio PLL

| Ball | UCF net | Dir. | Function | Status |
|---|---|---|---|---|
| T8 | `fpgaclk` | in | 16 MHz oscillator | **Verified** |
| P8 | `pll_in` | out | word clock to the PLL | **Verified** |
| R9 | `pll_out` | in | PLL output, 512 x word clock | **Verified** |
| P9 | `pll_cs_n` | out | PLL control port select, active low | **Verified** |
| T10 | `pll_sck` | out | PLL control clock | **Verified** |
| T7 | `pll_din` | out | PLL control data | **Verified** |

R9 is not on a dedicated clock ball: the UCF sets `CLOCK_DEDICATED_ROUTE = FALSE`.

### Ethernet

| Ball | UCF net | Dir. | Function | Status |
|---|---|---|---|---|
| C16 | `phy0_rclk` | out | port A, 50 MHz RMII clock | **Verified** |
| F16 | `phy0_txen` | out | port A, TX_EN | **Verified** |
| F15 | `phy0_txd<0>` | out | port A, TXD0 | **Verified** |
| F14 | `phy0_txd<1>` | out | port A, TXD1 | **Verified** |
| D16 | `phy0_rxd<0>` | in | port A, RXD0 | **Verified** |
| C15 | `phy0_rxd<1>` | in | port A, RXD1 | **Verified** |
| D14 | `phy0_dv` | in | port A, CRS_DV | **Verified** |
| D15 | `phy0_err` | in | port A, RXER | **Inferred** |
| K14 | `phy1_rclk` | out | port B, 50 MHz RMII clock | **Verified** |
| N16 | `phy1_txen` | out | port B, TX_EN (held low) | **Verified** |
| N14 | `phy1_txd<0>` | out | port B, TXD0 (held low) | **Verified** |
| P16 | `phy1_txd<1>` | out | port B, TXD1 (held low) | **Verified** |
| L14 | `phy1_rxd<0>` | in | port B, RXD0 | **Verified** |
| L16 | `phy1_rxd<1>` | in | port B, RXD1 | **Verified** |
| M15 | `phy1_dv` | in | port B, CRS_DV | **Verified** |
| M16 | `phy1_err` | in | port B, RXER | **Inferred** |
| E14 | `phymdc` | out | MDC, common to both PHYs | **Verified** |
| E16 | `phymdio` | in/out | MDIO, common to both PHYs | **Verified** |
| C11 | `n_phyrst` | out | reset of both PHYs, active low | **Inferred** |

Both ports carried 300,000 test frames each without error in a dedicated test gateware. The FPGA supplies the PHY
clock. The receive balls are also PHY configuration straps: keep them as inputs without pull resistors.

### Controller

| Ball | UCF net | Dir. | Function | Status |
|---|---|---|---|---|
| R14 | `spi_clk` | in | bus clock, shared with the configuration flash | **Verified** |
| P10 | `spi_mosi` | in | data to the FPGA, shared with the flash | **Verified** |
| T14 | `spi_miso` | out, three-state | data to the controller, shared with the flash | **Verified** |
| R5 | `sel0_n` | in | register bus select, active low | **Verified** |
| T4 | `sel1_n` | in | peripheral bus select, active low | **Verified** |
| T11 | `u1tx` | in | controller console output, 38400 baud | **Verified** |
| R11 | `u1rx` | in | controller console input (listen only) | **Inferred** |

### Converter board

| Ball | UCF net | Dir. | Function | Status |
|---|---|---|---|---|
| C4 | `mclk` | out | converter master clock | **Verified** |
| A5 | `bclk` | out | TDM bit clock | **Verified** |
| C5 | `fsync` | out | TDM frame sync | **Verified** |
| A6 | `adc_d0` | in | ADC data, 8 channels | **Verified** |
| M3 | `dac_d0` | out | DAC data, 8 channels | **Verified** |
| K1 | `ada_sclk` | out | control clock: ADC, DAC and preamplifier chain | **Verified** |
| K3 | `ada_sdout` | out | control data, same three destinations | **Verified** |
| L1 | `ada_slat` | out | preamplifier chain latch | **Verified** |
| L2 | `ada_soen_n` | out | preamplifier chain output enable, active low | **Verified** |
| L3 | `cs_da_n` | out | DAC control port select, active low | **Verified** |
| M1 | `cs_ad_n` | out | ADC control port select, active low | **Verified** |
| N3 | `adda_rst_n` | out | converter reset, active low | **Inferred** |

## Connected but not declared

| Ball | Function | Status |
|---|---|---|
| T2 | configuration flash select (CSO_B); used by the read-only flash bridge | **Verified** |
| B6 | second ADC data line; reads as constant zero on the SD8 | zero level **Verified**, function **Inferred** |
| A13, C12, A12, B12 | port A, AES50 sync pair A: TX, TX enable, RX, RX enable (low) | **Inferred** |
| B15, B14, C13, A14 | port A, AES50 sync pair B: same order | **Inferred** |
| H15, H16, G16, G14 | port B, AES50 sync pair A: same order | **Inferred** |
| K15, K16, J16, J13 | port B, AES50 sync pair B: same order | **Inferred** |
| T13, R13 | ULTRANET output A, plus and minus | **Inferred** |
| P12, P13 | ULTRANET output B, plus and minus | **Inferred** |
| T9 | PLL auxiliary output | **Inferred** |
| T5 | spare controller SPI select | **Inferred** |
| P11, T12 | second controller serial port, TX and RX | **Inferred** |

## Dedicated balls

| Ball | Function | Status |
|---|---|---|
| A15, B2, B1, B16 | JTAG TCK, TMS, TDI, TDO | **External**, wiring to X4 **Verified** |
| T15 | DONE | **External** |

R14, P10, T14 and T2 are the FPGA's own SPI configuration balls (CCLK, MOSI, DIN, CSO_B). After configuration the
controller drives R14 and P10. **A gateware must not drive them during normal operation.**

## Unknown

- Whether a resistor holds L2 high while the FPGA is being configured.
- Behaviour of the AES50 sync transceivers with these balls left as pulled-down inputs. No problem was seen.
