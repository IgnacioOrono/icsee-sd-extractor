# Formato WFS0.4

Descripción del formato en disco, obtenida por ingeniería inversa sobre una tarjeta de 64 GB
de una cámara iCSee X3-WQ-B.

1. [Convenciones](#1-convenciones)
2. [Distribución general](#2-distribución-general)
3. [Firma y cabecera](#3-firma-y-cabecera)
4. [Índice de bloques](#4-índice-de-bloques)
5. [Área de datos](#5-área-de-datos)
6. [Cuadros de video y audio](#6-cuadros-de-video-y-audio)
7. [Fotos](#7-fotos)
8. [Verificación](#8-verificación)
9. [Cuestiones abiertas](#9-cuestiones-abiertas)

## 1. Convenciones

- Los enteros son little-endian y sin signo. `u8`, `u16` y `u32` indican 8, 16 y 32 bits.
- Los offsets están en bytes; los que llevan `+` son relativos al inicio de la estructura.
- Un **sector** tiene 512 bytes. Un **bloque** es la unidad de asignación: 4096 sectores,
  2 MiB.
- Un **cuadro I** contiene una imagen completa y se decodifica solo. Un **cuadro P** codifica
  diferencias respecto de los anteriores.
- **Certeza.** C: confirmado con los datos. H: hipótesis. —: sin interpretar.
- Las fechas de los ejemplos son inventadas, también en hexadecimal.

### Fecha empaquetada

Todas las fechas usan un `u32` con resolución de un segundo, en la hora local de la cámara:

| Bits | 31–26 | 25–22 | 21–17 | 16–12 | 11–6 | 5–0 |
|---|---|---|---|---|---|---|
| Campo | año − 2000 | mes | día | hora | minuto | segundo |

Ejemplo: `1e a5 7e 50` → `0x507ea51e` → 2020-01-31 10:20:30.

## 2. Distribución general

```mermaid
flowchart TB
    subgraph M[Metadatos]
        direction LR
        A["0x0<br/>Firma"] --> B["0x2800<br/>Particiones"] --> C["0x3000<br/>Cabecera"] --> D["0x4400<br/>Copia de<br/>la cabecera"] --> E["0x17600<br/>Índice"] --> F["0x320000<br/>Mapa de<br/>bloques"]
    end
    subgraph D2[Área de datos]
        direction LR
        G["0x340000<br/>Bloques 0–63<br/>reservados"] --> H["Bloque 64 en adelante<br/>video, audio y fotos"]
    end
    M --> D2
```

| Offset | Contenido | Certeza |
|---|---|---|
| 0x0 | Sector de firma | C |
| 0x2800 | Tabla de particiones (contiene `de bc 9a 78`) | C |
| 0x3000 | Cabecera | C |
| 0x4400 | Copia de la cabecera, idéntica | C |
| 0x17600 | Índice: 29.309 registros de 32 bytes | C |
| 0x1a0000 | Posible copia del índice; solo contiene los 64 registros reservados | H |
| 0x320000 | Mapa de bloques, un byte por bloque | C |
| 0x340000 | Área de datos | C |

Las posiciones desde 0x17600 dependen del tamaño de la tarjeta y se leen de la cabecera.

La tabla de particiones declara dos: la de grabación, de 0x0727f000 sectores (57,2 GiB), y
otra de 0x00203000 sectores (1 GiB), cuyo contenido no se analizó.

En 0x1000000 permanece un sector de arranque exFAT, resto del formato de fábrica (H). Está
dentro de los bloques reservados, que la cámara no utiliza.

## 3. Firma y cabecera

### Sector de firma

| Offset | Valor | Certeza |
|---|---|---|
| 0x0 | `WFS0.4`, seguido de un byte nulo | C |
| 0x1fe | `XM` | C |

### Cabecera

| Offset | Tipo | Valor observado | Campo | Certeza |
|---|---|---|---|---|
| +0x10 | fecha | | Fin del último bloque de la tarjeta | C |
| +0x14 | fecha | | Inicio del bloque indicado en +0x18 | C |
| +0x18 | u32 | 2047 | Bloque más nuevo registrado | C |
| +0x1c | u32 | 2303 | Bloque más antiguo registrado | H |
| +0x20 | u32 | 29308 | Número del último bloque | C |
| +0x24 | fecha | | Grabación más antigua registrada | H |
| +0x28 | fecha | | Inicio del primer bloque no reservado | C |
| +0x2c | u32 | 512 | Bytes por sector | C |
| +0x30 | u32 | 4096 | Sectores por bloque | C |
| +0x38 | u32 | 64 | Bloques reservados | C |
| +0x3c | u32 | 0x1900 | Sector inicial del mapa de bloques | C |
| +0x44 | u32 | 0xbb | Sector inicial del índice | C |
| +0x48 | u32 | 0x1a00 | Sector inicial del área de datos | C |
| +0x4c | u32 | 29309 | Cantidad de bloques | C |

Los campos +0x14 a +0x1c no se actualizan en cada escritura: en la muestra estaban unos 10
minutos atrasados respecto del índice. La posición de escritura debe obtenerse del índice.

## 4. Índice de bloques

El índice tiene un registro de 32 bytes por bloque. El registro *n* describe el bloque *n*.

| Offset | Tipo | Campo | Certeza |
|---|---|---|---|
| +0 | u8 | 0 o 2; posible distinción entre grabación continua y por evento | H |
| +1 | u8 | Tipo de registro | C |
| +2 | u16 | En un inicio, cantidad de continuaciones; en una continuación, su número de orden | C |
| +4 | u32 | Bloque anterior; 0 si no hay | C |
| +8 | u32 | Bloque siguiente; 0 si es el último, 0xFFFFFFFF si está en curso | C |
| +12 | fecha | Inicio: de la grabación en un inicio, del bloque en una continuación | C |
| +16 | fecha | Fin, con el mismo criterio | C |
| +20 | u16 | Siempre 0 | — |
| +22 | u16 | Sectores utilizados en el último bloque | C |
| +24 | u32 | Bloque inicial de la grabación | C |
| +28 | u16 | 959 en la mayoría de los registros de fotos; 0 en los de video | — |
| +30 | u8 | 0 a 3 | — |
| +31 | u8 | Flujo: 3 video, 2 fotos | C |

| Tipo | Significado | Cantidad |
|---|---|---|
| 0x01 | Continuación | 27.004 |
| 0x02 | Inicio de grabación | 2.238 |
| 0x03 | Inicio de grabación, variante | 3 |
| 0xfe | Bloque reservado | 64 |

Ejemplo de un inicio en el bloque 2049, con 8 continuaciones:

```
02 02 08 00 | 00 00 00 00 | 02 08 00 00 | 00 a0 7e 50
68 a0 7e 50 | 00 00 a0 05 | 01 08 00 00 | 00 00 00 03
```

### Encadenamiento

Una grabación es una lista doblemente enlazada de bloques. Los bloques no son
necesariamente contiguos, porque los flujos de video y de fotos se intercalan:

```mermaid
flowchart LR
    A["Bloque 14995<br/>video"] -->|siguiente| B["Bloque 14997<br/>video"] -->|siguiente| C["Bloque 14998<br/>video"]
    B -->|anterior| A
    C -->|anterior| B
    F["Bloque 14996<br/>fotos"]
```

La lectura debe seguir los enlaces y no el orden físico. Un enlace es válido si el bloque de
destino es una continuación, su campo *anterior* apunta al de origen, comparte el bloque
inicial y su número de orden es el siguiente.

### Grabación circular

Cuando la tarjeta se llena, la cámara reutiliza los bloques más antiguos. La posición de
escritura es el punto del índice en que un bloque reciente precede al más antiguo.

### Mapa de bloques

| Valor | Bloque |
|---|---|
| 0 | Continuación |
| 1 | Inicio, tipo 0x03 |
| 2 | Inicio, tipo 0x02 |
| 3 | Reservado |

La correspondencia se cumple salvo en 22 de los 29.309 bloques. El índice es la fuente
confiable.

## 5. Área de datos

```
offset(bloque) = sector_datos × 512 + bloque × sectores_por_bloque × 512
               = 0x340000 + bloque × 0x200000
```

Los datos de una grabación forman un flujo continuo sobre sus bloques. Los cuadros pueden
cruzar el límite entre dos bloques, por lo que deben concatenarse antes de interpretarlos.

El último bloque se utiliza de manera parcial:

```mermaid
flowchart LR
    A["Cuadros de la<br/>grabación"] --> B["Relleno 0xFF<br/>menos de 1024 bytes"] --> C["Datos de una<br/>grabación anterior"]
```

El campo +22 del índice indica el final del relleno. Los datos posteriores pertenecen a
grabaciones sobrescritas y deben descartarse.

## 6. Cuadros de video y audio

Cada cuadro lleva una cabecera propietaria que comienza con `00 00 01` y un código de tipo:

| Código | Contenido | Cabecera |
|---|---|---|
| 0xFC | Cuadro I de H.265, con VPS, SPS, PPS e IDR | 16 bytes |
| 0xFD | Cuadro P de H.265 | 8 bytes |
| 0xFA | Audio G.711 A-law | 8 bytes |
| 0xFE | Foto JPEG (sección 7) | 16 bytes |

El cuadro siguiente comienza en `offset + cabecera + largo`.

### Cuadro I (0xFC)

`00 00 01 fc | 13 | 0c | 20 | a2 | 1e a5 7e 50 | 2b ac 01 00`

| Offset | Tipo | Campo | Ejemplo | Certeza |
|---|---|---|---|---|
| +4 | u8 | Códec | 0x13, H.265 | H |
| +5 | u8 | Cuadros por segundo | 12 | C |
| +6 | u8 | Ancho / 8, 8 bits bajos | 0x20 | C |
| +7 | u8 | Alto / 8 | 0xa2 → 1296 | C |
| +8 | fecha | Fecha y hora | 2020-01-31 10:20:30 | C |
| +12 | u32 | Largo del contenido | 109.611 | C |

El ancho está truncado: 2304 / 8 = 0x120 no entra en un byte. La resolución debe obtenerse
del SPS de H.265.

### Cuadro P (0xFD)

`00 00 01 fd | 74 34 00 00`

| Offset | Tipo | Campo | Certeza |
|---|---|---|---|
| +4 | u32 | Largo del contenido | C |

No incluye fecha.

### Audio (0xFA)

`00 00 01 fa | 0e | 02 | 40 01`

| Offset | Tipo | Campo | Ejemplo | Certeza |
|---|---|---|---|---|
| +4 | u8 | Códec | 0x0e, G.711 A-law | C |
| +5 | u8 | Frecuencia de muestreo | 0x02, 8 kHz | H |
| +6 | u16 | Largo del contenido | 320 bytes, 40 ms | C |

### Estructura temporal

```mermaid
flowchart LR
    I1["I<br/>10:20:30"] --> P1["47 cuadros P<br/>y audio intercalado"] --> I2["I<br/>10:20:34"] --> P2["47 cuadros P<br/>y audio intercalado"] --> I3["I<br/>10:20:38"]
```

Hay un cuadro I cada 48 cuadros, es decir, cada 4 segundos a 12 cuadros por segundo. Cada
grabación comienza con un cuadro I y termina con un cuadro completo.

## 7. Fotos

Los bloques del flujo 2 contienen imágenes JPEG de 800x448, tomadas cada 30 a 35 segundos.
Comienzan con un directorio de 0x40000 bytes con entradas de 64 bytes:

`05 a0 7e 50 | 00 00 04 00 | 25 cb 00 00 | 00 …`

| Offset | Tipo | Campo | Certeza |
|---|---|---|---|
| +0 | fecha | Fecha y hora; 0xFFFFFFFF si la entrada está libre | C |
| +4 | u32 | Offset de la foto dentro del bloque | C |
| +8 | u32 | Largo, incluida la cabecera | C |

Cada foto lleva una cabecera de 16 bytes:

`00 00 01 fe | 02 40 00 00 | 05 a0 7e 50 | 15 cb 00 00`

| Offset | Tipo | Campo | Certeza |
|---|---|---|---|
| +4 | 4 bytes | Constante `02 40 00 00` | — |
| +8 | fecha | Fecha y hora | C |
| +12 | u32 | Largo del JPEG | C |

## 8. Verificación

| Afirmación | Prueba | Resultado |
|---|---|---|
| Tamaños de cabecera y campos de largo | Encadenar cuadros en 64 MiB | 13.240 cuadros sin saltos |
| Estructura del índice | Recorrer todas las grabaciones | 2.241 listas coherentes, sin bloques huérfanos |
| Geometría y fechas | Comparar la fecha de cada cuadro I con la de su bloque en el índice | 89 de 89 |
| Control negativo de lo anterior | Desplazar el área de datos ±256 KiB | 87 y 81 de 89 |
| Contenido H.265 | Decodificar con ffmpeg | 4.268 cuadros sin errores |
| Continuidad entre grabaciones | Analizar una hora, 12 grabaciones | Sin cuadros perdidos ni repetidos |
| Tasa de cuadros y audio | Comparar con el reloj durante 352 s | 12,000 fps y 352,00 s de audio |
| Directorio de fotos | Comparar directorio, cabecera y JPEG | 29 de 29 en un bloque |

### Reproducción

Las herramientas de `scripts/` trabajan sobre volcados parciales. `inicio.bin` contiene los
primeros 64 MiB; `medio.bin`, 64 MiB a partir del MiB 30000:

    sudo dd if=/dev/sdX of=muestras/inicio.bin bs=1M count=64
    sudo dd if=/dev/sdX of=muestras/medio.bin bs=1M skip=30000 count=64

| Comando | Función |
|---|---|
| `python3 scripts/buscar_codigos.py muestras/medio.bin` | Cuenta códigos de inicio y unidades NAL |
| `python3 scripts/recorrer_cuadros.py muestras/medio.bin` | Encadena los cuadros por su largo |
| `python3 scripts/medir_tiempos.py muestras/medio.bin` | Mide la regularidad de video y audio |
| `python3 scripts/leer_indice.py muestras/inicio.bin` | Lee y valida el índice |
| `python3 scripts/cruzar_indice.py muestras/inicio.bin muestras/medio.bin --mib 30000` | Compara el índice con el video |
| `python3 scripts/extraer_crudo.py muestras/medio.bin salida/prueba` | Separa H.265 y G.711 |
| `python3 scripts/leer_fotos.py bloque.bin` | Valida un bloque de fotos |

## 9. Cuestiones abiertas

- Significado de los campos +0, +28 y +30 del registro del índice y del tipo 0x03.
- Numeración del campo *flujo* en equipos con más de una cámara.
- Contenido de la segunda partición.
- Código 0xF9, mencionado en otros equipos Xiongmai y ausente en las muestras.
- Diferencias con WFS0.3 y WFS0.5.

## Referencia

El significado de algunos campos de la cabecera se contrastó con
[sleuthkit4.9.0-wfs](https://github.com/gbatmobile/sleuthkit4.9.0-wfs).
