/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL: string;
  readonly VITE_RECURSION_LIMIT?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
