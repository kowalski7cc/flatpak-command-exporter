import sys
from pathlib import Path


SOURCE_DIRECTORY = Path(str(__file__)).resolve().parent.parent / "src"
source_directory = str(SOURCE_DIRECTORY)
if source_directory not in sys.path:
    sys.path.insert(0, source_directory)
