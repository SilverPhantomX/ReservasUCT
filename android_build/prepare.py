"""Prepara la revisión de p4a usada por Buildozer a partir de buildozer.spec."""
from configparser import ConfigParser
from pathlib import Path
from subprocess import check_output, run


RAIZ = Path(__file__).resolve().parents[1]


def ajustar(archivo, original, cambio):
    contenido = archivo.read_text(encoding="utf-8")
    if cambio in contenido and original not in contenido:
        return
    if contenido.count(original) != 1:
        raise SystemExit(f"No coincide el contexto de la receta fijada: {archivo.name}")
    archivo.write_text(contenido.replace(original, cambio, 1), encoding="utf-8")


def preparar():
    config = ConfigParser(interpolation=None)
    config.read(RAIZ / "buildozer.spec", encoding="utf-8")
    app = config["app"]
    fuente = RAIZ / app["p4a.source_dir"]
    if not fuente.exists():
        fuente.parent.mkdir(parents=True, exist_ok=True)
        run([
            "git", "clone", "--depth", "1", "--branch", app["p4a.branch"],
            "https://github.com/kivy/python-for-android.git", str(fuente),
        ], check=True)
    actual = check_output(["git", "-C", str(fuente), "rev-parse", "HEAD"], text=True).strip()
    if actual != app["p4a.commit"]:
        raise SystemExit(f"python-for-android tiene una revisión distinta: {actual}")

    receta = fuente / "pythonforandroid/recipes/kivy"
    # Kivy 2.3.2 ya tiene la corrección ast.Str. Cython 3.1.6 soporta
    # CPython 3.14, incluyendo el intérprete nativo que construye los wheels.
    ajustar(receta / "__init__.py",
            'hostpython_prerequisites = ["cython>=0.29.1,<=3.0.12"]\n',
            'hostpython_prerequisites = ["cython==3.1.6"]\n')
    ajustar(receta / "__init__.py", '        "no-ast-str.patch"\n',
            '        "cython-python314.patch",\n')
    (receta / "cython-python314.patch").write_text(
        '--- a/pyproject.toml\n+++ b/pyproject.toml\n@@ -4,4 +4,4 @@\n'
        '     "wheel~=0.44.0",\n     "packaging>=24.0,<26",\n'
        '-    "cython>=0.29.1,<=3.0.11",\n+    "cython==3.1.6",\n'
        "     'kivy_deps.gstreamer_dev~=0.3.3; sys_platform == \"win32\"',\n",
        encoding="utf-8", newline="\n",
    )
    # Evita reusar restos de pip al repetir una compilación interrumpida.
    ajustar(fuente / "pythonforandroid/build.py",
            "shprint(host_python, '-m', 'venv', 'venv')",
            "shprint(host_python, '-m', 'venv', '--clear', 'venv')")
    print(f"python-for-android preparado: {actual}")


if __name__ == "__main__":
    preparar()
