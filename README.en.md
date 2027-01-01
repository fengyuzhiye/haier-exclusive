# Haier Exclusive

A Home Assistant custom integration for Haier Smart Home washers and dryers.

> Fork notice: this project is a derivative of banto6/haier v1.2.0 (Apache-2.0).
> All credit for the original integration goes to banto6 and its contributors.
> Please star the upstream project: https://github.com/banto6/haier

## What this fork adds

- select.*_unifiedprogramsettings_sel: choose a wash/dry program from HA.
- haier.start_program service: resolves the program id from the device model, powers on, writes the program, verifies by read-back, then starts.
- Busy guard: refuses to change or start while the appliance is running.
- Dryer model filtering for firmware-unsupported programs.
- [OBS] structured trace logs.
- haier.raw_command debug service.

See CHANGELOG.md for details.

## Install

1. Copy custom_components/haier into <config>/custom_components/haier/.
2. Restart Home Assistant.
3. Settings > Devices & Services > Add Integration > Haier > sign in with your Haier account.

This repository contains no accounts, tokens, IPs or device IDs. Login happens locally in your HA.

## Usage

action: haier.start_program
data:
  device_id: "your_device_id"
  program: "Quick Wash"
response_variable: res

Returns ok/program_id/verified, or ok:false with error.

## Known limitations

- Cloud-only programs may still require the official app/cloud.
- Supported programs differ by model; some are hidden automatically.
- The appliance ignores program commands while powered off.
- A pending unfinished cycle may resume and skip to spin; cancel it on the panel or app first.

## License

Apache License 2.0. See LICENSE and NOTICE. Original project: banto6/haier.