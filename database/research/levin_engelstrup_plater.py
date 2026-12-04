"""Export two registered, grayscale source crops for the Engelstrup viewer."""

from PIL import Image

from levin_engelstrup import LANDMARKS, ROOT, analyse, fit


def export():
    data = analyse()  # also verifies both input digests
    frames = {}
    for key, source in data["sources"].items():
        with Image.open(ROOT / source["path"]) as image:
            frames[key] = image.convert("L").resize(source["preview_px"], Image.Resampling.LANCZOS)

    rotation, offset = fit(LANDMARKS[:3])
    inverse = 1 / rotation
    shift = -offset * inverse
    frames["rubbing"] = frames["rubbing"].transform(
        frames["graphic"].size, Image.Transform.AFFINE,
        (inverse.real, -inverse.imag, shift.real, inverse.imag, inverse.real, shift.imag),
        Image.Resampling.BICUBIC, fillcolor=255,
    )
    destination = ROOT.parent / "website/public/levin/figurar"
    for key, suffix in (("graphic", "grafikk"), ("rubbing", "frottasje")):
        crop = frames[key].crop((60, 40, 940, 730))
        if key == "rubbing":
            crop = crop.point(lambda value: round(round(value * 31 / 255) * 255 / 31))
        crop.save(destination / f"engelstrup-{suffix}.webp", lossless=True, method=6)


if __name__ == "__main__":
    export()
