import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Junta classes do Tailwind, resolvendo conflitos (a última vence). */
export function cn(...entradas: ClassValue[]): string {
  return twMerge(clsx(entradas));
}

/** O nome do produto: não se traduz. */
export const MARCA = "SenpAI";
