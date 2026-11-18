"""Generate the synthetic job photos in data/photos/ with SD-Turbo (same tool as HW1).

One photo per sample job (J01-J06, shown on the Snap & scope page) and one per gold test job
(G01-G25, scored by tests/eval_snap_scope.py). Three gold photos are degraded on purpose so the
wider-shot fallback has something real to catch: G13 is blurred, G14 is a blurry extreme
close-up, G25 is nearly black.

Run once from the repo root (needs diffusers + torch; about a minute on an M-series Mac):
    HF_HUB_DISABLE_XET=1 python scripts/make_photos.py
The model is stabilityai/sd-turbo, run locally, so there is no image licensing question.
Every prompt, seed and post-processing step is written to data/photos/manifest.json.
"""
import json
from pathlib import Path

import torch
from diffusers import AutoPipelineForText2Image
from PIL import ImageEnhance, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "data" / "photos"
STYLE = ", amateur smartphone photo, realistic, natural indoor light, home interior, sharp focus"

PROMPTS = {
    # sample jobs (data/sample_jobs.json)
    "J01": "leaking P-trap pipe under a kitchen sink, wet cabinet floor, water drops",
    "J02": "white electrical wall outlet with black scorch marks around the socket, bedroom wall",
    "J03": "outdoor air conditioner condenser unit beside a stucco house, desert yard, bright sun",
    "J04": "open dishwasher with dirty standing water in the bottom, kitchen",
    "J05": "gas water heater in a garage corner, copper gas line and valve",
    "J06": "old rusty air conditioner condenser unit on a concrete pad, stucco wall",
    # gold test jobs (tests/gold_jobs.json)
    "G01": "tall white tank water heater in a utility closet",
    "G02": "white toilet in a small bathroom, tank lid off, flapper visible",
    "G03": "residential breaker panel with the door open, one breaker switched off",
    "G04": "beige light switch on a hallway wall, slightly discolored plate",
    "G05": "carbon monoxide alarm on a wall next to a furnace closet door",
    "G06": "brown water stain on a white ceiling with a drip, living room",
    "G07": "evaporative swamp cooler box on a flat roof, desert neighborhood",
    "G08": "white gas stove top with black burner grates, kitchen",
    "G09": "garbage disposal unit under a kitchen sink, pipes",
    "G10": "front load clothes dryer in a laundry room, lint on the floor",
    "G11": "long jagged crack across a white living room ceiling",
    "G12": "puddle of water on the floor around the base of a water heater, wall outlet nearby",
    "G13": "kitchen counter with an appliance",
    "G14": "copper pipe joint under a sink",
    "G15": "open stainless refrigerator freezer with an empty ice maker bin",
    "G16": "plain ceiling light fixture in an empty spare bedroom",
    "G17": "slow draining shower floor drain with standing water, tile shower",
    "G18": "clay tile roof with several missing tiles exposing black underlayment",
    "G19": "white GFCI outlet beside a bathroom sink",
    "G20": "thermostat on a wall showing a high indoor temperature",
    "G21": "fist sized hole in drywall behind a door, doorknob height",
    "G22": "water meter in an in-ground box with the dial visible",
    "G23": "residential electrical panel with the cover off, wires",
    "G24": "flat carport roof with cracked and bubbling white coating",
    "G25": "hall closet with an air handler and water heater",
}


def degrade(pid, img):
    """Post-processing for the three fallback photos. Returns (image, note)."""
    if pid == "G13":
        return img.filter(ImageFilter.GaussianBlur(9)), "Gaussian blur radius 9 (too blurry)"
    if pid == "G14":
        w, h = img.size
        crop = img.crop((w * 3 // 8, h * 3 // 8, w * 5 // 8, h * 5 // 8)).resize((w, h))
        return crop.filter(ImageFilter.GaussianBlur(4)), "center 25% crop upscaled, blur radius 4 (too close)"
    if pid == "G25":
        return ImageEnhance.Brightness(img).enhance(0.12), "brightness x0.12 (too dark)"
    return img, ""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    device = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
    dtype = torch.float16 if device != "cpu" else torch.float32
    pipe = AutoPipelineForText2Image.from_pretrained("stabilityai/sd-turbo", torch_dtype=dtype).to(device)
    manifest = []
    for i, (pid, prompt) in enumerate(PROMPTS.items()):
        seed = 552 + i
        gen = torch.Generator("cpu").manual_seed(seed)
        img = pipe(prompt + STYLE, num_inference_steps=2, guidance_scale=0.0, generator=gen,
                   height=512, width=512).images[0]
        img, note = degrade(pid, img)
        img.save(OUT / f"{pid}.jpg", quality=85)
        manifest.append({"file": f"{pid}.jpg", "job": pid, "prompt": prompt + STYLE, "seed": seed,
                         "model": "stabilityai/sd-turbo", "steps": 2, "post_processing": note})
        print(pid, "saved", note)
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1))


if __name__ == "__main__":
    main()
