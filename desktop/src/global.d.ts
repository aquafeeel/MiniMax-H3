import type { DesktopApi } from './shared/contracts';
declare global { interface Window { desktopApi: DesktopApi & { copy(value: string): Promise<void> } } }
export {};
