// Shared Windows/Linux test configuration. Only processes owned by tests are stopped.
import {existsSync} from 'node:fs';
import {resolve} from 'node:path';

export function pythonExecutable(web = process.cwd()) {
  return process.env.DISPENSALUD_PYTHON ?? resolve(web,
    process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python');
}

export function browserOptions() {
  const preferred = process.env.DISPENSALUD_BROWSER;
  const brave = 'C:/Program Files/BraveSoftware/Brave-Browser/Application/brave.exe';
  return {headless: true, ...(preferred ? {executablePath: preferred} :
    process.platform === 'win32' && existsSync(brave) ? {executablePath: brave} : {})};
}
