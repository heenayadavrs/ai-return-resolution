# Third-party notices

This project pins dependencies and model checkpoints. Do not describe the entire
stack as “100% open-source” without verifying each downloaded weight and asset.

## Runtime / libraries

| Component | License (verify at install) | Source |
|-----------|----------------------------|--------|
| open_clip (repository code) | MIT | https://github.com/mlfoundations/open_clip |
| open_clip checkpoint `ViT-B-32` / `laion2b_s34b_b79k` | Verify on OpenCLIP / LAION model card before redistribution | https://github.com/mlfoundations/open_clip |
| PyTorch | BSD-style | https://github.com/pytorch/pytorch |
| FastAPI | MIT | https://github.com/tiangolo/fastapi |
| Next.js | MIT | https://github.com/vercel/next.js |
| PostgreSQL | PostgreSQL License | https://www.postgresql.org |
| pgvector | PostgreSQL License | https://github.com/pgvector/pgvector |
| Recharts | MIT | https://github.com/recharts/recharts |
| Pillow | HPND | https://python-pillow.org |

## Recommended README language

> Local-first, no paid inference API required for the MVP. Exact model checkpoints
> and third-party assets are pinned and their licenses are documented.

## Pinned vision checkpoint

- Model: `ViT-B-32`
- Pretrained tag: `laion2b_s34b_b79k`
- Loaded via `open_clip.create_model_and_transforms` at backend startup.
