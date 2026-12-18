import { compose, ownsStack } from "./stack";

export default async function globalTeardown(): Promise<void> {
  if (ownsStack && !process.env.E2E_KEEP_STACK) compose("down", "-v", "--remove-orphans");
}
