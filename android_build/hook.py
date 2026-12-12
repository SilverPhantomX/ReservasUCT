from pathlib import Path
from shutil import copyfile


def before_apk_assemble(toolchain):
    """Instala la excepción HTTP únicamente en el source set debug de Gradle."""
    recurso = Path("src/debug/res/xml/turtly_network.xml")
    if toolchain.args.build_mode == "debug":
        recurso.parent.mkdir(parents=True, exist_ok=True)
        copyfile(Path(__file__).with_name("network_security_debug.xml"), recurso)
    else:
        recurso.unlink(missing_ok=True)
