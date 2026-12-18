import { baseURL } from "./playwright.config";
import { compose, ownsStack } from "./stack";

export default async function globalSetup(): Promise<void> {
  if (ownsStack) {
    compose("down", "-v", "--remove-orphans"); // leftovers from an interrupted run
    compose("up", "-d", "--build", "--wait");
  }
  // Wait until the app answers, whoever started it.
  const deadline = Date.now() + 90_000;
  while (Date.now() < deadline) {
    try {
      if ((await fetch(`${baseURL}/api/health`)).ok) return;
    } catch {
      // not up yet
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`${baseURL} did not become healthy`);
}
