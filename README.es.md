# icsee-sd-extractor

Extracción de video de tarjetas SD de cámaras iCSee / XMEye (WFS0.4).

[English](README.md)

Las cámaras IP con módulo Xiongmai (apps iCSee y XMEye) graban en la microSD con
**WFS0.4**, un sistema de archivos propietario. Los sistemas operativos no lo reconocen:
Windows muestra la tarjeta como RAW y pide formatearla, y Linux no puede montarla.

Este proyecto lee la tarjeta directamente, sin la app, y exporta cualquier rango horario a
un único archivo MP4. Se desarrolló y se aplicó sobre una cámara iCSee **X3-WQ-B** con una
tarjeta de 64 GB.

> [!WARNING]
> No formatear la tarjeta cuando el sistema operativo lo ofrezca. El formateo puede
> destruir las grabaciones.

## Características

- Lee un dispositivo de bloque o una imagen de disco, siempre en modo solo lectura.
- Selecciona un rango horario y une todas las grabaciones que abarca.
- Copia el video H.265 sin recodificar y convierte el audio G.711 a AAC.
- Genera una tasa de cuadros constante, como requieren los editores de video.
- Informa los tramos faltantes, los datos ilegibles y los cambios de hora de la cámara.
- Salida opcional en H.264 con inicio exacto al cuadro (`--editable`).

## Requisitos

- Linux
- Python 3.10 o superior (solo biblioteca estándar)
- `ffmpeg` y `ffprobe`; soporte de `libx264` para `--editable`

## Uso

Identificar la tarjeta por su tamaño:

    lsblk -o NAME,SIZE,RO,MODEL

Extraer un rango horario:

    sudo ./extraer.sh /dev/sdX -o salida/ \
        --desde "2020-01-31 10:00" --hasta "2020-01-31 11:00"

Los permisos de administrador solo se necesitan para leer el dispositivo. Con una imagen de
disco no hacen falta.

| Opción | Descripción |
|---|---|
| `--desde`, `--hasta` | Límites del rango, en la hora local de la cámara |
| `-o`, `--salida` | Directorio de salida (por defecto, `salida/`) |
| `--editable` | Recodifica a H.264 con inicio exacto al cuadro |
| `--separados` | Un archivo por grabación, sin recortar |
| `--parte RUTA@OFFSET` | Agrega un volcado parcial ubicado en un offset de la tarjeta |

Sin `--editable`, la salida comienza en el cuadro clave anterior más cercano, hasta 4
segundos antes de la hora pedida. Nunca se sobrescriben archivos existentes.

### Tamaño y tiempo

| Modo | Tamaño por hora | Proceso por hora |
|---|---|---|
| Por defecto | 660 MB | 3,5 min |
| `--editable` | 5,5 GB (estimado) | 1 h (estimado) |

Medido en una máquina virtual de 4 núcleos, con video de 2304x1296 a 12 fps.

## Funcionamiento

```mermaid
flowchart LR
    A[Tarjeta o imagen] --> B[Firma<br/>y cabecera]
    B --> C[Índice]
    C --> D[Grabaciones<br/>del rango]
    D --> E[Separación<br/>de cuadros]
    E --> F[Video H.265]
    E --> G[Audio G.711]
    F --> H[Marcas de tiempo]
    G --> I[Alineación, AAC]
    H --> J[MP4]
    I --> J
    J --> K[Validación]
```

| Documento | Contenido |
|---|---|
| [docs/formato.md](docs/formato.md) | Formato WFS0.4 en disco: distribución, índice y cabeceras de cuadro |
| [docs/extractor.md](docs/extractor.md) | Diseño del extractor: unión, tiempos, alineación del audio y validación |

## Compatibilidad

| Cámara | Tarjeta | Formato | Video | Audio | Estado |
|---|---|---|---|---|---|
| iCSee X3-WQ-B | microSD de 64 GB | WFS0.4 | H.265, 2304x1296, 12 fps | G.711 A-law, 8 kHz | Funciona |

No se probó otro hardware. Las tarjetas que no coinciden con la firma o la geometría
conocidas se rechazan con un mensaje de error.

Limitaciones actuales:

- No se admiten cámaras H.264, WFS0.3 ni WFS0.5.
- Sin probar en Windows ni macOS.
- Todavía no se verificó la importación en editores de video concretos.

## Estructura del repositorio

| Ruta | Contenido |
|---|---|
| `xmwfs/` | Biblioteca del formato: índice, bloques y separación de cuadros |
| `camreader/` | Selección del rango, unión y salida a MP4 |
| `scripts/` | Herramientas de análisis del formato |
| `docs/` | Documentación técnica |
| `tests/` | Pruebas con datos sintéticos |

Las pruebas se ejecutan con `python3 -m unittest`.

## Contribuciones

Se aceptan reportes de otros modelos de cámara mediante la plantilla de issue *Camera
report*. No adjuntar videos, imágenes ni volcados de la tarjeta: contienen material privado.

## Licencia

[MIT](LICENSE). Proyecto sin relación con Xiongmai, iCSee ni XMEye.
