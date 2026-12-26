# icsee-sd-extractor

Video extraction from iCSee / XMEye camera SD cards (WFS0.4).

[Español](README.es.md)

Xiongmai-based IP cameras (iCSee and XMEye apps) record to a microSD card using **WFS0.4**,
a proprietary file system. Operating systems do not recognize it: Windows reports the card
as RAW and asks to format it, and Linux cannot mount it.

This project reads the card directly, without the app, and exports any time range as a
single MP4 file. It was developed for and applied to an iCSee **X3-WQ-B** camera with a
64 GB card.

> [!WARNING]
> Do not format the card when the operating system offers to. Formatting may destroy the
> recordings.

## Features

- Reads a block device or a disk image, always in read-only mode.
- Selects a time range and joins every recording it spans.
- Copies the H.265 stream without re-encoding; converts G.711 audio to AAC.
- Writes a constant frame rate, as required by video editors.
- Reports missing footage, unreadable data and camera clock changes.
- Optional H.264 output with a frame-accurate start (`--editable`).

## Requirements

- Linux
- Python 3.10 or later (standard library only)
- `ffmpeg` and `ffprobe`; `libx264` support for `--editable`

## Usage

Identify the card by its size:

    lsblk -o NAME,SIZE,RO,MODEL

Extract a time range (`--desde`: from, `--hasta`: to):

    sudo ./extraer.sh /dev/sdX -o output/ \
        --desde "2020-01-31 10:00" --hasta "2020-01-31 11:00"

Root is only needed to read the block device. Disk images do not require it.

| Option | Description |
|---|---|
| `--desde`, `--hasta` | Range limits, in the camera's local time |
| `-o`, `--salida` | Output directory (default: `salida/`) |
| `--editable` | Re-encode to H.264 with a frame-accurate start |
| `--separados` | One file per recording, untrimmed |
| `--parte PATH@OFFSET` | Add a partial dump located at a byte offset of the card |

Without `--editable`, the output starts at the closest preceding keyframe, up to 4 seconds
before the requested time. Existing files are never overwritten.

### Size and time

| Mode | Size per hour | Processing time per hour |
|---|---|---|
| Default | 660 MB | 3.5 min |
| `--editable` | 5.5 GB (estimated) | 1 h (estimated) |

Measured on a 4-core virtual machine with 2304x1296 video at 12 fps.

## Operation

```mermaid
flowchart LR
    A[Card or image] --> B[Signature<br/>and header]
    B --> C[Index]
    C --> D[Recordings<br/>in range]
    D --> E[Frame<br/>parser]
    E --> F[H.265 video]
    E --> G[G.711 audio]
    F --> H[Timestamps]
    G --> I[Alignment, AAC]
    H --> J[MP4]
    I --> J
    J --> K[Validation]
```

| Document (Spanish) | Contents |
|---|---|
| [docs/formato.md](docs/formato.md) | WFS0.4 on-disk format: layout, index, frame headers |
| [docs/extractor.md](docs/extractor.md) | Extractor design: joining, timing, audio alignment, validation |

## Compatibility

| Camera | Card | Format | Video | Audio | Status |
|---|---|---|---|---|---|
| iCSee X3-WQ-B | 64 GB microSD | WFS0.4 | H.265, 2304x1296, 12 fps | G.711 A-law, 8 kHz | Working |

No other hardware has been tested. Cards that do not match the known signature or geometry
are rejected with an error message.

Current limitations:

- H.264 cameras, WFS0.3 and WFS0.5 are not supported.
- Windows and macOS are untested.
- Import into specific video editors has not been verified yet.
- Command-line options and messages are in Spanish.

## Repository structure

| Path | Contents |
|---|---|
| `xmwfs/` | Format library: index, blocks and frame parser |
| `camreader/` | Range selection, joining and MP4 output |
| `scripts/` | Format analysis tools |
| `docs/` | Technical documentation |
| `tests/` | Tests based on synthetic data |

Run the tests with `python3 -m unittest`.

## Contributing

Reports for other camera models are welcome through the *Camera report* issue template.
Do not attach videos, pictures or card dumps: they contain private footage.

## License

[MIT](LICENSE). This project is not affiliated with Xiongmai, iCSee or XMEye.
