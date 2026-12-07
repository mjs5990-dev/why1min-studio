"""PE 파일이 불러오는 DLL 목록 출력 (빌드 진단용).

사용: python tools/pe_imports.py 파일1 [파일2 ...]
"""
import sys

import pefile


def main(paths):
    for path in paths:
        print("==", path)
        try:
            pe = pefile.PE(path)
        except Exception as e:  # noqa: BLE001
            print("   (읽기 실패:", e, ")")
            continue
        for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
            print("    ", entry.dll.decode(errors="replace"))
        for entry in getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", []):
            print("   D", entry.dll.decode(errors="replace"))


if __name__ == "__main__":
    main(sys.argv[1:])
