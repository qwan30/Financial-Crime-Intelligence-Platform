# FCIP Case Workbench frontend

This directory contains the React and TypeScript frontend architecture for the analyst workbench. The existing FastAPI-served static workbench remains available while this app is introduced as a separately buildable surface.

## Local development

```powershell
npm install
npm run dev
```

The Vite development server proxies `/cases` to `http://127.0.0.1:8766`. Set `VITE_API_ORIGIN` to use another API origin.

## Production build

```powershell
npm run build
```

The generated static assets are written to `dist`. Authentication is handled by the existing bearer-token API contract and no credentials are stored in browser storage.
