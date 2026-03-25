#!/usr/bin/env python3
"""Run Sentinelle Archivistique Streamlit frontend."""

import subprocess
import sys
from pathlib import Path

def main():
    """Run the Streamlit frontend."""
    print("🏛️ Sentinelle Archivistique Frontend")
    print("=" * 40)
    print()

    # Find project root
    project_root = Path(__file__).parent.parent

    # Run streamlit
    frontend_path = project_root / "src" / "sentinelle" / "frontend.py"

    if not frontend_path.exists():
        print(f"❌ Frontend file not found: {frontend_path}")
        sys.exit(1)

    print(f"📱 Starting Streamlit frontend...")
    print(f"📍 Open http://localhost:8501 in your browser")
    print()

    try:
        subprocess.run(
            ["streamlit", "run", str(frontend_path)],
            cwd=str(project_root),
        )
    except KeyboardInterrupt:
        print("\n\n👋 Frontend stopped by user")
        sys.exit(0)
    except FileNotFoundError:
        print("❌ Streamlit not found. Install with: pip install streamlit")
        sys.exit(1)


if __name__ == "__main__":
    main()
