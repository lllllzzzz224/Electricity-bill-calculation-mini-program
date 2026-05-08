import json
import sys


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"ok": False, "error": "missing image path"}, ensure_ascii=False))
        return 2

    image_path = sys.argv[1]

    try:
        from paddleocr import PaddleOCR
    except Exception as exc:  # pragma: no cover
        print(json.dumps({"ok": False, "error": f"import paddleocr failed: {exc}"}, ensure_ascii=False))
        return 3

    try:
        ocr = PaddleOCR(use_angle_cls=True, lang="ch")
        raw = ocr.ocr(image_path, cls=True)
        lines = []
        for block in raw or []:
            for item in block or []:
                try:
                    text = item[1][0]
                except Exception:
                    continue
                if text:
                    lines.append(str(text))
        print(json.dumps({"ok": True, "lines": lines}, ensure_ascii=False))
        return 0
    except Exception as exc:  # pragma: no cover
        print(json.dumps({"ok": False, "error": f"run ocr failed: {exc}"}, ensure_ascii=False))
        return 4


if __name__ == "__main__":
    raise SystemExit(main())

