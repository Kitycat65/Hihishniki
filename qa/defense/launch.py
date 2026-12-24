"""Use the production launch flags with an isolated data root for this run."""
from pathlib import Path
import runpy
import sys


root = Path(__file__).resolve().parents[2]
mode, directory = sys.argv[1:3]
isolated_root = Path(directory).resolve(strict=True)


class DefensePath(type(Path())):
    @classmethod
    def home(cls):
        return isolated_root


launcher = root / "backend" / "start_mvp.py"
sys.path.insert(0, str(launcher.parent))
main = runpy.run_path(str(launcher))["main"]
# Only the launcher's profile path is redirected. The editor and server stay intact.
main.__globals__["Path"] = DefensePath
sys.argv = [str(launcher), mode, "--defense", "--picker"]
if mode == "local":
    sys.argv.append("--running-ollama")
main()
