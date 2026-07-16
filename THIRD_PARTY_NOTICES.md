# Third-party notices

PermitSignal integrates with separately installed upstream projects. Their source is not
relicensed by this repository.

- Crawl4AI — Apache-2.0 — web crawling and normalization
- Docling — MIT — layout-aware document conversion; selected models may have separate licenses
- PaddleOCR — Apache-2.0 — scanned-document OCR

Exact commits are recorded in `upstream.lock.json`. Before distributing a production image,
generate an SBOM and review every transitive package and model license.

