"""
One-off script to upload all images in static/product_images/ to Cloudinary
and update matching products and blueprints in MongoDB with their secure URLs.

Usage:
  1. Ensure .env (or environment variables) contains:
       MONGO_URI=...
       CLOUDINARY_URL=cloudinary://<api_key>:<api_secret>@<cloud_name>
     (or CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET)
  2. Install dependencies:
       pip install cloudinary pymongo python-dotenv
  3. Run:
       python scripts/migrate_images_to_cloudinary.py
  4. Once verified on the live site, you can remove static/product_images/.
"""

import os
import sys
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

import cloudinary
import cloudinary.uploader

IMAGE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "static",
    "product_images",
)
VALID_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}


def configure_cloudinary():
    if os.environ.get("CLOUDINARY_URL"):
        cloudinary.config(secure=True)
        return
    required = ("CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET")
    missing = [k for k in required if not os.environ.get(k)]
    if missing:
        print(
            "Missing Cloudinary env vars. Set CLOUDINARY_URL or "
            + ", ".join(missing),
            file=sys.stderr,
        )
        sys.exit(1)
    cloudinary.config(
        cloud_name=os.environ["CLOUDINARY_CLOUD_NAME"],
        api_key=os.environ["CLOUDINARY_API_KEY"],
        api_secret=os.environ["CLOUDINARY_API_SECRET"],
        secure=True,
    )


def main():
    configure_cloudinary()
    skip_db = "--skip-db" in sys.argv
    mongo_uri = os.environ.get("MONGO_URI")
    if not skip_db and not mongo_uri:
        print("Missing MONGO_URI environment variable. Pass --skip-db to upload only.", file=sys.stderr)
        sys.exit(1)

    if not os.path.isdir(IMAGE_DIR):
        print(f"Image directory not found: {IMAGE_DIR}", file=sys.stderr)
        sys.exit(1)

    products_col = None
    blueprints_col = None
    if not skip_db:
        client = MongoClient(mongo_uri)
        db = client["authchain"]
        products_col = db["products"]
        blueprints_col = db["blueprints"]

    files = sorted(
        f for f in os.listdir(IMAGE_DIR)
        if os.path.splitext(f)[1].lower() in VALID_EXTS
    )
    print(f"Found {len(files)} images in {IMAGE_DIR}")

    uploaded = 0
    products_updated = 0
    blueprints_updated = 0

    for filename in files:
        filepath = os.path.join(IMAGE_DIR, filename)
        stem = os.path.splitext(filename)[0]
        public_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in stem).strip("_")

        result = cloudinary.uploader.upload(
            filepath,
            folder="authchain/products",
            public_id=public_id,
            overwrite=True,
            resource_type="image",
        )
        url = result["secure_url"]
        uploaded += 1

        if not skip_db:
            p_res = products_col.update_many(
                {"image": filename},
                {"$set": {"image": url}},
            )
            b_res = blueprints_col.update_many(
                {"image": filename},
                {"$set": {"image": url}},
            )
            products_updated += p_res.modified_count
            blueprints_updated += b_res.modified_count
            print(
                f"[{uploaded}/{len(files)}] {filename} -> {url} "
                f"(products: {p_res.modified_count}, blueprints: {b_res.modified_count})"
            )
        else:
            print(f"[{uploaded}/{len(files)}] {filename} -> {url}")

    print(
        f"\nDone! Uploaded {uploaded} images. "
        f"Updated {products_updated} product docs and {blueprints_updated} blueprint docs."
    )


if __name__ == "__main__":
    main()
