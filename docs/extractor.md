# Diseño del extractor

Este documento describe cómo se obtiene un único MP4 a partir de las grabaciones de la
tarjeta. El formato de origen está definido en [formato.md](formato.md).

1. [Arquitectura](#1-arquitectura)
2. [Selección y lectura](#2-selección-y-lectura)
3. [Separación de cuadros](#3-separación-de-cuadros)
4. [Modelo de tiempos](#4-modelo-de-tiempos)
5. [Alineación del audio](#5-alineación-del-audio)
6. [Generación del MP4](#6-generación-del-mp4)
7. [Validación y errores](#7-validación-y-errores)

## 1. Arquitectura

```mermaid
flowchart TB
    CLI["camreader/__main__.py<br/>línea de comandos"] --> EX["camreader/extraer.py<br/>planificación y salida"]
    EX --> TI["camreader/tiempos.py<br/>reloj y huecos"]
    EX --> CU["xmwfs/cuadros.py<br/>separación de cuadros"]
    EX --> WF["xmwfs/wfs.py<br/>índice y bloques"]
    CU --> WF
    WF --> T[(Tarjeta o imagen)]
    EX --> FF[ffmpeg / ffprobe]
```

`xmwfs` interpreta los bytes de la tarjeta y no conoce el concepto de rango ni de MP4.
`camreader` trabaja con grabaciones y cuadros, y no interpreta estructuras en disco.

La extracción hace dos pasadas sobre los datos:

```mermaid
sequenceDiagram
    participant T as Tarjeta
    participant E as Extractor
    participant F as ffmpeg
    E->>T: Pasada 1: leer cuadros del rango
    T-->>E: Fechas, cantidad de cuadros y audio
    E->>E: Planificar inicio, fin y huecos
    E->>F: Audio alineado
    F-->>E: AAC
    E->>T: Pasada 2: leer video
    T-->>E: Cuadros H.265
    E->>F: Video por tubería, más el AAC
    F-->>E: MP4
    E->>E: Validar y renombrar
```

La primera pasada solo guarda el audio, que es pequeño. El video se transmite a ffmpeg sin
copia intermedia. Usar una sola pasada obligaría a alimentar dos tuberías a la vez, con
riesgo de bloqueo mutuo.

## 2. Selección y lectura

La cámara divide la filmación en grabaciones sucesivas. Para un rango [desde, hasta) se
toman las grabaciones de video que cumplen `fin > desde` e `inicio < hasta`, ordenadas por
fecha.

En la tarjeta analizada, 1.734 de las 1.755 transiciones entre grabaciones consecutivas no
presentan diferencia de tiempo y 16 presentan un segundo. Concatenarlas reconstruye la
filmación continua.

De cada grabación se leen los bloques siguiendo la lista enlazada. El último se corta en la
cantidad de sectores que indica el índice, para excluir datos de grabaciones anteriores.

## 3. Separación de cuadros

El separador recibe bloques y mantiene un búfer, porque un cuadro puede abarcar dos. Acepta
un cuadro solo si a continuación hay otra cabecera, relleno final o el fin de los datos.

```mermaid
stateDiagram-v2
    [*] --> Cabecera
    Cabecera --> Contenido: cabecera válida
    Cabecera --> Busqueda: cabecera inválida
    Contenido --> Cabecera: sigue otra cabecera
    Contenido --> Busqueda: continuación inválida
    Busqueda --> Cabecera: código encontrado
    Cabecera --> [*]: relleno o fin
    Busqueda --> [*]: fin de datos
```

La comprobación posterior evita que un largo corrupto descarte los cuadros siguientes. Los
tramos omitidos se informan con su tamaño.

## 4. Modelo de tiempos

Solo los cuadros I llevan fecha, con resolución de un segundo. La hora de cada cuadro se
calcula contando desde un cuadro de referencia:

```
hora(n) = hora_referencia + n / fps
```

En cada cuadro I se compara la hora calculada con la registrada. Si difieren en más de 1,5
segundos, se registra una discontinuidad y se toma una nueva referencia.

| Diferencia | Interpretación | Resultado |
|---|---|---|
| Hasta 1,5 s | Redondeo de la fecha | Sin efecto |
| Positiva | Falta video | El tramo se omite y se informa |
| Negativa | La cámara atrasó su reloj | Se conserva el video y se informa |

Las marcas de tiempo del archivo se asignan por número de cuadro, `n / fps`, de modo que la
tasa es constante. Como consecuencia, los tramos faltantes no dejan espacio en la salida.

### Límites del rango

Un flujo copiado sin recodificar debe comenzar en un cuadro I. El modo por defecto utiliza el
último cuadro I anterior o igual a `desde`. El modo `--editable` decodifica desde ese cuadro
y descarta los anteriores a la hora pedida.

## 5. Alineación del audio

El audio G.711 a 8 kHz ocupa un byte por muestra, por lo que su posición esperada es:

```
bytes_esperados = cuadros_de_video / fps × 8000
```

El intercalado normal produce oscilaciones de alrededor de 100 ms. En cada cuadro I, si la
diferencia supera 250 ms, se inserta silencio o se recorta el excedente. Al final se ajusta a
la duración exacta del video. Así, una pérdida de datos no desplaza el resto del audio.

## 6. Generación del MP4

| | Por defecto | `--editable` |
|---|---|---|
| Video | H.265 copiado | H.264, CRF 18, un cuadro clave por segundo, sin cuadros B |
| Audio | AAC, 48 kHz | AAC, 48 kHz |
| Tasa de cuadros | Constante | Constante |
| Inicio | Cuadro I anterior | Exacto |

Un flujo H.265 crudo no contiene marcas de tiempo. En la copia se asignan con el filtro de
bitstream `setts`:

```
setts=pts=N/(fps*TB):dts=N/(fps*TB):duration=1/(fps*TB)
```

La escala de tiempo de la pista es `fps × 1000`, para que la duración de cada cuadro sea un
número entero.

El audio se entrega a ffmpeg como WAV A-law con paquetes grandes (`-max_size`). Leído como
A-law crudo, ffmpeg lo divide en paquetes de 40 ms; el resultado es idéntico, pero tarda el
doble.

## 7. Validación y errores

El archivo se genera en un directorio temporal dentro del de salida. Recibe su nombre
definitivo solo después de comprobar con ffprobe:

- códecs de video y audio;
- cantidad de cuadros, igual a la planificada;
- tasa de cuadros constante, igual a la nominal;
- duración del video, y diferencia con el audio menor a 100 ms.

| Situación | Comportamiento |
|---|---|
| Firma, marca o geometría desconocidas | Error; no se procesa |
| Primera cabecera dañada | Se usa la copia |
| Lista de bloques incoherente | Se usa la parte válida y se informa |
| Datos ilegibles | Se omiten y se informa |
| Cambio de resolución o de tasa de cuadros | Error, con la hora del cambio |
| Video que no es H.265 | Error |
| Espacio insuficiente | Error antes de escribir; no se estima en `--editable` |
| Archivo de salida existente | Error; no se sobrescribe |
