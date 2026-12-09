import json
import shutil
from pathlib import Path

from db_postgres_helpers import get_videos_by_code
from rich.console import Console

console = Console()

OUTPUT_DIR = Path(__file__).parent / "generated" / Path(__file__).stem
shutil.rmtree(OUTPUT_DIR, ignore_errors=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


if __name__ == "__main__":
    from jet.transformers.object import make_serializable

    code = "toen"
    videos = get_videos_by_code(code)
    videos_file = OUTPUT_DIR / "videos.json"
    videos_file.write_text(
        json.dumps(make_serializable(videos), indent=2, ensure_ascii=False)
    )

    console.print(f"\n[bold]Saved files:[/]")
    for f in sorted(OUTPUT_DIR.iterdir()):
        console.print(f"  📄 [link=file://{f}]{f.name}[/link]")
