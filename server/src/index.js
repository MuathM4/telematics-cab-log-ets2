import fs from 'node:fs';
import path from 'node:path';
import { createDatabase } from './db.js';
import { createApp } from './app.js';

const ROOT_ENV_PATH = path.resolve(import.meta.dirname, '..', '..', '.env');
if (fs.existsSync(ROOT_ENV_PATH) && typeof process.loadEnvFile === 'function') {
  process.loadEnvFile(ROOT_ENV_PATH);
}

const PORT = Number(process.env.PORT || 3001);
const HOST = process.env.HOST || '127.0.0.1';
const isPublicBind = HOST !== '127.0.0.1' && HOST !== 'localhost' && HOST !== '::1';
const WEB_DIST_DIR = path.resolve(import.meta.dirname, '..', '..', 'web', 'dist');

const db = createDatabase();
const app = createApp({
  db,
  requireKeyAlways: isPublicBind,
  webDistDir: WEB_DIST_DIR
});

app.listen(PORT, HOST, () => {
  console.log(`Telematics Cab Log listening on http://${HOST}:${PORT}`);
});
