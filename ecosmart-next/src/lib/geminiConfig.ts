import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { parseEnv } from "node:util";

const PLACEHOLDER_KEYS = new Set(["your_api_key_here", "your_gemini_api_key", "replace_me"]);

function usableKey(value: string | undefined): string {
  const key = value?.trim() || "";
  return key && !PLACEHOLDER_KEYS.has(key.toLowerCase()) ? key : "";
}

export function getGeminiApiKey(): string {
  const runtimeKey = usableKey(process.env.GEMINI_API_KEY);
  if (runtimeKey) return runtimeKey;

  const workingDirectory = process.cwd();
  const appDirectory = existsSync(resolve(workingDirectory, "src", "app"))
    ? workingDirectory
    : resolve(workingDirectory, "ecosmart-next");
  const envFiles = [
    resolve(appDirectory, ".env.local"),
    resolve(appDirectory, ".env"),
    resolve(appDirectory, "..", ".env"),
  ];

  for (const envFile of envFiles) {
    if (!existsSync(envFile)) continue;
    const key = usableKey(parseEnv(readFileSync(envFile, "utf8")).GEMINI_API_KEY);
    if (key) return key;
  }

  return "";
}
