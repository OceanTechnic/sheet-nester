# Sheet Metal Nesting

> [!IMPORTANT]
> Warning this project is experimental and not production-ready. It is a let's say a proof of concept for a semestral project and should not be used in real production environments without significant improvements and testing.
> And to be completely honest, the code is a bit of a mess and not very well-structured, but it works and that's what matters for a semestral project.
> And for sure there are many edge cases and bugs in the nesting algorithm, but it was fun to implement, and it does a decent job for simple cases.
> Most of this code was written in TypeScript due to me being more comfortable with it, but I had to switch to python as the semestral project required it, so there are some parts that are a bit hacky and not very pythonic and AI was helping to rewrite it with me into a working state :P

Semestral project for sheet metal part management and automatic nesting of DXF parts onto a sheet.

## Quick peek
![img.png](img.png)

## What It Does

- stores uploaded DXF files in the `dxf/` folder
- stores application data in `SQLite`
- imports sample parts from `parts.yaml` on first startup
- provides a `FastAPI` REST API for:
  - part upload and management
  - sheet definition and management
  - asynchronous nesting jobs
  - nesting history
  - SVG preview and nested-sheet DXF export
- provides a React GUI in Slovak for the operator

## Backend

Main API entrypoint:

- `main.py`

Important folders:

- `app/` - backend source code
- `dxf/` - uploaded and sample DXF files
- `data/` - SQLite database and generated job artifacts
- `gui/` - React frontend

## API Overview

Main endpoints:

- `GET /api/health`
- `GET /api/parts`
- `POST /api/parts`
- `PATCH /api/parts/{part_id}`
- `PUT /api/parts/{part_id}/file`
- `DELETE /api/parts/{part_id}`
- `GET /api/sheets`
- `POST /api/sheets`
- `DELETE /api/sheets/{sheet_id}`
- `GET /api/jobs`
- `POST /api/jobs/nest`
- `GET /api/jobs/{job_id}`
- `GET /files/{path}`

## Run Backend

Install dependencies:

```bash
pip install -r requirements.txt
```

Start API:

```bash
uvicorn main:app --reload
```

Default backend URL:

```txt
http://127.0.0.1:8000
```

## Run Frontend

Go to the frontend folder:

```bash
cd gui
```

Install dependencies:

```bash
npm install
```

Start development server:

```bash
npm run dev
```

Default frontend URL:

```txt
http://127.0.0.1:5173
```

The Vite config proxies `/api` and `/files` to the backend.

## Nesting Logic

The current implementation uses practical school-scope geometric nesting:

- DXF geometry is converted into 2D polygons
- parts can rotate in `15°` steps
- only parts with the same `material` and `thickness` as the target sheet can be nested together
- the algorithm places larger parts first and searches for valid positions that minimize vertical growth
- output includes:
  - part placements
  - material usage percent
  - waste percent
  - estimated used material cost
  - estimated waste cost
  - SVG preview
  - DXF export of the nested sheet

## Notes

- On first startup, sample data from `parts.yaml` is imported into `SQLite`.
- After import, the app works from the database and generated files in `data/`.

## How to run
- Make sure you have python and nodejs installed
- Go to /gui folder run yarn install
- Install python dependecies
- Run python project
- Run gui by running yarn dev

## How to use
- Please check video.mp4 for quick video tutorial

![video.mp4](video.mp4)