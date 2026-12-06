import { loadParcelDetails, type ParcelDetails, type ParcelFeature } from './parcel-data';

type Pending = { controller: AbortController; promise: Promise<ParcelDetails | null>; users: number };
const keyFor = (feature: ParcelFeature) => feature.properties.pnu + ':' + feature.properties.source_edition;

export class ParcelDetailRequests {
  private cache = new Map<string, ParcelDetails>();
  private pending = new Map<string, Pending>();

  constructor(private readonly load = loadParcelDetails, private readonly limit = 200) {}

  clear() {
    for (const entry of this.pending.values()) entry.controller.abort();
    this.pending.clear();
    this.cache.clear();
  }

  invalidate(pnu: string, keepEdition?: string | null) {
    const prefix = pnu + ':';
    const keep = keepEdition ? prefix + keepEdition : '';
    for (const key of this.cache.keys()) if (key.startsWith(prefix) && key !== keep) this.cache.delete(key);
    for (const [key, entry] of this.pending) {
      if (key.startsWith(prefix) && key !== keep) {
        this.pending.delete(key);
        entry.controller.abort();
      }
    }
  }

  get(feature: ParcelFeature, signal: AbortSignal): Promise<ParcelDetails | null> {
    if (signal.aborted) return Promise.reject(new DOMException('Aborted', 'AbortError'));
    const key = keyFor(feature);
    const cached = this.cache.get(key);
    if (cached) return Promise.resolve(cached);
    let entry = this.pending.get(key);
    if (!entry) {
      const controller = new AbortController();
      const pending: Pending = { controller, users: 0, promise: Promise.resolve(null) };
      pending.promise = this.load(feature, controller.signal).then(value => {
        if (controller.signal.aborted || this.pending.get(key) !== pending) throw new DOMException('Aborted', 'AbortError');
        if (value) {
          this.cache.set(key, value);
          while (this.cache.size > this.limit) this.cache.delete(this.cache.keys().next().value!);
        }
        return value;
      }).finally(() => {
        if (this.pending.get(key) === pending) this.pending.delete(key);
      });
      this.pending.set(key, pending);
      entry = pending;
    }
    const current = entry;
    current.users++;
    return new Promise((resolve, reject) => {
      let finished = false;
      const finish = () => {
        if (finished) return false;
        finished = true;
        signal.removeEventListener('abort', abort);
        current.users--;
        if (!current.users && this.pending.get(key) === current) {
          this.pending.delete(key);
          current.controller.abort();
        }
        return true;
      };
      const abort = () => { if (finish()) reject(new DOMException('Aborted', 'AbortError')); };
      signal.addEventListener('abort', abort, { once: true });
      current.promise.then(value => { if (finish()) resolve(value); }, error => { if (finish()) reject(error); });
    });
  }
}
