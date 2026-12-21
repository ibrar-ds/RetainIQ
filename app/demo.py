"""Generate a small historical upload without accessing the shop database."""

from pathlib import Path

from app.services.history_csv import TEMPLATE

SAMPLE = (TEMPLATE
          + "DEMO-1,2024-05-10,D01,Demo One,,,PEN,2,3.50,5.00\r\n"
          + "DEMO-1,2024-05-10,D01,Demo One,,,BOOK,1,8.00,5.00\r\n"
          + "DEMO-2,2024-05-10,D02,Demo Two,,,BOOK,1,8.00,8.00\r\n").encode()


def generate(path: Path) -> None:
    """Allow repeated use while preserving any existing user file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as output:
            output.write(SAMPLE)
    except FileExistsError:
        if path.read_bytes() != SAMPLE:
            raise FileExistsError(f"Existing file differs. Move it first: {path}") from None


if __name__ == "__main__":
    target = Path("data/demo_sales.csv")
    generate(target)
    print(target)
