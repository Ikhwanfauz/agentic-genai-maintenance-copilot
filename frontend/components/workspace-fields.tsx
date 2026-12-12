import { formatRunTime } from "../lib/workspace-presentation";

export function RunTime({ value }: { value: string }) {
  return <time dateTime={value}>{formatRunTime(value)}</time>;
}
