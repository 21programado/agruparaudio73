import csv
import hashlib
import os
import re
import shutil
import threading
import tkinter as tk
import wave
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

try:
    from mutagen import File as MutagenFile
except ImportError:
    MutagenFile = None

EXTENSIONES_AUDIO = {
    ".mp3", ".wav", ".ogg", ".flac", ".m4a",
    ".aac", ".wma", ".opus", ".aiff", ".alac"
}

CARACTERES_INVALIDOS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanear_nombre(texto: str, respaldo: str) -> str:
    limpio = CARACTERES_INVALIDOS_RE.sub("_", texto).strip().strip(".")
    return limpio if limpio else respaldo


def formatear_duracion(segundos: float | None) -> str:
    if segundos is None or segundos < 0:
        return ""
    total_seg = round(segundos)
    horas, resto = divmod(total_seg, 3600)
    minutos, seg = divmod(resto, 60)
    if horas > 0:
        return f"{horas:02d}:{minutos:02d}:{seg:02d}"
    return f"{minutos:02d}:{seg:02d}"


def obtener_duracion_segundos(ruta: Path) -> float | None:
    if MutagenFile is not None:
        try:
            audio_obj = MutagenFile(ruta)
            if audio_obj is not None and getattr(audio_obj, "info", None) is not None:
                length = getattr(audio_obj.info, "length", None)
                if length is not None and length >= 0:
                    return float(length)
        except Exception:
            pass

    if ruta.suffix.lower() == ".wav":
        try:
            with wave.open(str(ruta), "rb") as wav_file:
                tasa = wav_file.getframerate()
                cuadros = wav_file.getnframes()
                if tasa > 0:
                    return cuadros / float(tasa)
        except Exception:
            pass

    return None


def calcular_sha256(ruta: Path, tam_bloque: int = 1024 * 1024) -> str:
    hasher = hashlib.sha256()
    with open(ruta, "rb") as f:
        while True:
            bloque = f.read(tam_bloque)
            if not bloque:
                break
            hasher.update(bloque)
    return hasher.hexdigest()


def es_subruta(posible_subruta: Path, carpeta_base: Path) -> bool:
    try:
        posible_subruta.relative_to(carpeta_base)
        return True
    except ValueError:
        return False


class AudioAgrupadorApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Agrupador y Renombrador de Audios")
        self.root.geometry("800x610")
        self.root.minsize(680, 520)

        self.origen_var = tk.StringVar()
        self.destino_var = tk.StringVar()
        self.accion_var = tk.StringVar(value="copiar")
        self.evitar_duplicados_var = tk.BooleanVar(value=True)
        self.prefijo_var = tk.StringVar(value="audio")
        self.relleno_var = tk.IntVar(value=3)
        self.incluir_subcarpetas_var = tk.BooleanVar(value=True)
        self.orden_var = tk.StringVar(value="carpeta_y_nombre")
        self.generar_csv_var = tk.BooleanVar(value=True)
        self.nombre_csv_var = tk.StringVar(value="indice_audios.csv")

        self._construir_interfaz()

    def _construir_interfaz(self):
        pad = {"padx": 10, "pady": 5}

        # Carpetas
        frame_carpetas = ttk.LabelFrame(self.root, text="Carpetas", padding=10)
        frame_carpetas.pack(fill="x", **pad)

        ttk.Label(frame_carpetas, text="Carpeta origen:").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(frame_carpetas, textvariable=self.origen_var).grid(row=0, column=1, sticky="ew", padx=6, pady=3)
        ttk.Button(frame_carpetas, text="Seleccionar...", command=self._seleccionar_origen).grid(row=0, column=2, pady=3)

        ttk.Label(frame_carpetas, text="Carpeta destino:").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(frame_carpetas, textvariable=self.destino_var).grid(row=1, column=1, sticky="ew", padx=6, pady=3)
        ttk.Button(frame_carpetas, text="Seleccionar...", command=self._seleccionar_destino).grid(row=1, column=2, pady=3)

        frame_carpetas.columnconfigure(1, weight=1)

        # Operación y duplicados
        frame_modo = ttk.LabelFrame(self.root, text="Operación y duplicados", padding=10)
        frame_modo.pack(fill="x", **pad)

        ttk.Label(frame_modo, text="Acción con archivos:").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Radiobutton(
            frame_modo,
            text="Copiar (mantiene originales intactos)",
            variable=self.accion_var,
            value="copiar"
        ).grid(row=0, column=1, sticky="w", padx=6, pady=2)
        ttk.Radiobutton(
            frame_modo,
            text="Mover (traslada al destino)",
            variable=self.accion_var,
            value="mover"
        ).grid(row=0, column=2, sticky="w", padx=6, pady=2)

        ttk.Checkbutton(
            frame_modo,
            text="Omitir duplicados exactos (comparación por contenido SHA-256)",
            variable=self.evitar_duplicados_var
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 2))

        # Agrupación, salida y CSV
        frame_config = ttk.LabelFrame(self.root, text="Agrupación, salida y CSV", padding=10)
        frame_config.pack(fill="x", **pad)

        ttk.Label(frame_config, text="Prefijo:").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(frame_config, textvariable=self.prefijo_var, width=16).grid(row=0, column=1, sticky="w", padx=6, pady=3)

        ttk.Label(frame_config, text="Dígitos (ej. 3 = 001):").grid(row=0, column=2, sticky="w", padx=(12, 0), pady=3)
        ttk.Spinbox(frame_config, from_=1, to=6, textvariable=self.relleno_var, width=6).grid(row=0, column=3, sticky="w", padx=6, pady=3)

        ttk.Checkbutton(
            frame_config,
            text="Buscar en subcarpetas (agrupar todo)",
            variable=self.incluir_subcarpetas_var
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=3)

        ttk.Label(frame_config, text="Orden de lista:").grid(row=1, column=2, sticky="w", padx=(12, 0), pady=3)
        combo_orden = ttk.Combobox(
            frame_config,
            textvariable=self.orden_var,
            state="readonly",
            width=22,
            values=["carpeta_y_nombre", "nombre_archivo", "fecha_modificacion"]
        )
        combo_orden.grid(row=1, column=3, sticky="w", padx=6, pady=3)

        ttk.Checkbutton(
            frame_config,
            text="Generar CSV de correspondencia:",
            variable=self.generar_csv_var
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=3)

        ttk.Label(frame_config, text="Archivo CSV:").grid(row=2, column=2, sticky="w", padx=(12, 0), pady=3)
        ttk.Entry(frame_config, textvariable=self.nombre_csv_var, width=25).grid(row=2, column=3, sticky="w", padx=6, pady=3)

        # Acciones y progreso
        frame_accion = ttk.Frame(self.root, padding=(10, 2))
        frame_accion.pack(fill="x")

        self.btn_procesar = ttk.Button(
            frame_accion,
            text="Iniciar proceso",
            command=self._iniciar_proceso
        )
        self.btn_procesar.pack(side="left")

        self.btn_limpiar = ttk.Button(
            frame_accion,
            text="Limpiar registro",
            command=self._limpiar_log
        )
        self.btn_limpiar.pack(side="left", padx=(8, 0))

        self.lbl_estado = ttk.Label(frame_accion, text="Listo")
        self.lbl_estado.pack(side="left", padx=12)

        self.barra = ttk.Progressbar(self.root, mode="determinate")
        self.barra.pack(fill="x", padx=10, pady=(4, 5))

        # Log
        frame_log = ttk.LabelFrame(self.root, text="Registro de actividad", padding=8)
        frame_log.pack(fill="both", expand=True, **pad)

        self.log_area = scrolledtext.ScrolledText(frame_log, height=11, state="disabled", font=("Consolas", 9))
        self.log_area.pack(fill="both", expand=True)

    def _seleccionar_origen(self):
        carpeta = filedialog.askdirectory(title="Selecciona la carpeta de audios")
        if carpeta:
            self.origen_var.set(carpeta)

    def _seleccionar_destino(self):
        carpeta = filedialog.askdirectory(title="Selecciona la carpeta destino")
        if carpeta:
            self.destino_var.set(carpeta)

    def _limpiar_log(self):
        self.log_area.configure(state="normal")
        self.log_area.delete("1.0", "end")
        self.log_area.configure(state="disabled")

    def _log(self, mensaje: str):
        self.root.after(0, self._append_log, mensaje)

    def _append_log(self, mensaje: str):
        self.log_area.configure(state="normal")
        self.log_area.insert("end", mensaje + "\n")
        self.log_area.see("end")
        self.log_area.configure(state="disabled")

    def _buscar_audios(self, origen: Path, destino: Path) -> list[Path]:
        archivos: list[Path] = []
        excluir_destino = es_subruta(destino, origen) and destino != origen

        if self.incluir_subcarpetas_var.get():
            for ruta_actual, subcarpetas, nombres in os.walk(origen):
                actual_path = Path(ruta_actual).resolve()
                if excluir_destino:
                    subcarpetas[:] = [
                        d for d in subcarpetas
                        if not es_subruta((actual_path / d).resolve(), destino)
                    ]
                    if es_subruta(actual_path, destino):
                        continue

                for nombre in nombres:
                    archivo = actual_path / nombre
                    if archivo.suffix.lower() in EXTENSIONES_AUDIO:
                        archivos.append(archivo)
        else:
            for archivo in origen.iterdir():
                if archivo.is_file() and archivo.suffix.lower() in EXTENSIONES_AUDIO:
                    archivos.append(archivo.resolve())

        modo = self.orden_var.get()
        if modo == "nombre_archivo":
            archivos.sort(key=lambda p: p.name.lower())
        elif modo == "fecha_modificacion":
            archivos.sort(key=lambda p: p.stat().st_mtime)
        else:
            archivos.sort(
                key=lambda p: (
                    str(p.relative_to(origen).parent).lower(),
                    p.name.lower()
                )
            )

        return archivos

    def _iniciar_proceso(self):
        origen_str = self.origen_var.get().strip()
        destino_str = self.destino_var.get().strip()
        accion = self.accion_var.get()
        evitar_duplicados = self.evitar_duplicados_var.get()
        prefijo = sanear_nombre(self.prefijo_var.get().strip(), "audio")
        crear_csv = self.generar_csv_var.get()
        nombre_csv = sanear_nombre(self.nombre_csv_var.get().strip(), "indice_audios.csv")

        if not nombre_csv.lower().endswith(".csv"):
            nombre_csv += ".csv"

        try:
            relleno = int(self.relleno_var.get())
            if not (1 <= relleno <= 6):
                raise ValueError()
        except (tk.TclError, ValueError):
            messagebox.showwarning("Dígitos", "Ingresa un número entero de dígitos entre 1 y 6.")
            return

        if not origen_str or not Path(origen_str).is_dir():
            messagebox.showwarning("Carpeta origen", "Selecciona una carpeta de origen válida.")
            return

        if not destino_str:
            messagebox.showwarning("Carpeta destino", "Selecciona una carpeta de destino válida.")
            return

        origen = Path(origen_str).resolve()
        destino = Path(destino_str).resolve()

        if origen == destino:
            messagebox.showwarning("Misma carpeta", "Elige una carpeta destino distinta a la de origen.")
            return

        if accion == "mover":
            confirmar = messagebox.askyesno(
                "Confirmar mover archivos",
                "Elegiste MOVER los archivos: se trasladarán desde la carpeta origen al destino.\n\n¿Deseas continuar?"
            )
            if not confirmar:
                return

        try:
            destino.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror("Carpeta destino", f"No se pudo crear la carpeta destino:\n{exc}")
            return

        self.prefijo_var.set(prefijo)
        self.nombre_csv_var.set(nombre_csv)

        self._limpiar_log()
        self.btn_procesar.configure(state="disabled")
        self.lbl_estado.configure(text="Buscando archivos...")
        self.barra["value"] = 0

        hilo = threading.Thread(
            target=self._procesar_audios,
            args=(origen, destino, accion, evitar_duplicados, prefijo, relleno, crear_csv, nombre_csv),
            daemon=True
        )
        hilo.start()

    def _procesar_audios(
        self,
        origen: Path,
        destino: Path,
        accion: str,
        evitar_duplicados: bool,
        prefijo: str,
        relleno: int,
        crear_csv: bool,
        nombre_csv: str
    ):
        try:
            audios = self._buscar_audios(origen, destino)
            total = len(audios)

            if total == 0:
                self._log("No se encontraron archivos de audio en la carpeta seleccionada.")
                self.root.after(0, lambda: self.lbl_estado.configure(text="Sin resultados"))
                return

            if crear_csv and MutagenFile is None:
                self._log("Nota: 'mutagen' no está instalado; solo se leerá duración en archivos WAV.")

            verbo_gerundio = "Moviendo" if accion == "mover" else "Copiando"
            verbo_pasado = "movido" if accion == "mover" else "copiado"
            self._log(f"Encontrados {total} archivos de audio. Modo: {accion.upper()}...")
            self.root.after(0, lambda: self.barra.configure(maximum=total))

            hashes_vistos: dict[str, str] = {}
            filas_csv: list[list[str | int | float]] = []
            contador_salida = 0
            omitidos_duplicados = 0
            errores = 0

            for idx, ruta_original in enumerate(audios, start=1):
                relativo = ruta_original.relative_to(origen)
                subcarpeta = str(relativo.parent) if str(relativo.parent) != "." else ""
                extension = ruta_original.suffix.lower()

                try:
                    tamano_bytes = ruta_original.stat().st_size
                    dur_seg = obtener_duracion_segundos(ruta_original)
                    dur_seg_redondeada = round(dur_seg, 2) if dur_seg is not None else ""
                    dur_legible = formatear_duracion(dur_seg)

                    if evitar_duplicados:
                        digest = calcular_sha256(ruta_original)
                        if digest in hashes_vistos:
                            omitidos_duplicados += 1
                            referencia_orig = hashes_vistos[digest]
                            self._log(f"[{idx}/{total}] DUPLICADO omitido: {relativo} (igual a {referencia_orig})")
                            filas_csv.append([
                                "",
                                "duplicado_omitido",
                                referencia_orig,
                                ruta_original.name,
                                subcarpeta,
                                extension.lstrip("."),
                                tamano_bytes,
                                dur_seg_redondeada,
                                dur_legible,
                                str(relativo),
                                str(ruta_original)
                            ])
                            continue
                        hashes_vistos[digest] = str(relativo)

                    contador_salida += 1
                    nuevo_nombre = f"{prefijo}_{str(contador_salida).zfill(relleno)}{extension}"
                    ruta_destino = destino / nuevo_nombre

                    if accion == "mover":
                        shutil.move(str(ruta_original), str(ruta_destino))
                    else:
                        shutil.copy2(ruta_original, ruta_destino)

                    info_dur = f" | {dur_legible}" if dur_legible else ""
                    self._log(f"[{idx}/{total}] {relativo}  -->  {nuevo_nombre} ({tamano_bytes} B{info_dur})")

                    filas_csv.append([
                        contador_salida,
                        verbo_pasado,
                        "",
                        nuevo_nombre,
                        ruta_original.name,
                        subcarpeta,
                        extension.lstrip("."),
                        tamano_bytes,
                        dur_seg_redondeada,
                        dur_legible,
                        str(relativo),
                        str(ruta_original)
                    ])

                except Exception as file_exc:
                    errores += 1
                    self._log(f"[{idx}/{total}] ERROR en {relativo}: {file_exc}")
                    filas_csv.append([
                        "",
                        "error",
                        str(file_exc),
                        "",
                        ruta_original.name,
                        subcarpeta,
                        extension.lstrip("."),
                        "",
                        "",
                        "",
                        str(relativo),
                        str(ruta_original)
                    ])

                finally:
                    self.root.after(
                        0,
                        lambda v=idx, t=total, vg=verbo_gerundio: (
                            self.barra.configure(value=v),
                            self.lbl_estado.configure(text=f"{vg} {v} de {t}...")
                        )
                    )

            ruta_csv = None
            if crear_csv and filas_csv:
                ruta_csv = destino / nombre_csv
                with open(ruta_csv, mode="w", newline="", encoding="utf-8-sig") as f_csv:
                    writer = csv.writer(f_csv)
                    writer.writerow([
                        "orden",
                        "estado",
                        "detalle_duplicado_o_error",
                        "archivo_nuevo",
                        "archivo_original",
                        "subcarpeta_origen",
                        "formato",
                        "tamano_bytes",
                        "duracion_segundos",
                        "duracion_formato",
                        "ruta_relativa_origen",
                        "ruta_completa_original"
                    ])
                    writer.writerows(filas_csv)
                self._log(f"\nCSV generado en: {ruta_csv}")

            resumen = (
                f"Archivos {verbo_pasado}s: {contador_salida}\n"
                f"Duplicados omitidos: {omitidos_duplicados}\n"
                f"Errores: {errores}\n\n"
                f"Carpeta destino:\n{destino}"
            )
            if ruta_csv:
                resumen += f"\n\nCSV guardado en:\n{ruta_csv}"

            self._log(f"\nFinalizado -> {verbo_pasado}s: {contador_salida} | duplicados: {omitidos_duplicados} | errores: {errores}")
            self.root.after(
                0,
                lambda msg=resumen: (
                    self.lbl_estado.configure(text="Completado"),
                    messagebox.showinfo("Proceso finalizado", msg)
                )
            )
        except Exception as exc:
            self._log(f"\nError crítico: {exc}")
            self.root.after(
                0,
                lambda: (
                    self.lbl_estado.configure(text="Error"),
                    messagebox.showerror("Error", str(exc))
                )
            )
        finally:
            self.root.after(0, lambda: self.btn_procesar.configure(state="normal"))


if __name__ == "__main__":
    app_root = tk.Tk()
    AudioAgrupadorApp(app_root)
    app_root.mainloop()