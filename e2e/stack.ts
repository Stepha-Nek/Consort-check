import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

export const PROJECT = "consort-check-e2e";
export const ownsStack = !process.env.E2E_BASE_URL;

export function compose(...args: string[]): void {
  execFileSync("docker", ["compose", "-p", PROJECT, "-f", path.join(root, "docker-compose.yaml"), ...args], {
    cwd: root,
    stdio: "inherit",
    env: {
      ...process.env,
      APP_PORT: process.env.E2E_APP_PORT ?? "18100",
      DB_PORT: process.env.E2E_DB_PORT ?? "15532",
    },
  });
}
