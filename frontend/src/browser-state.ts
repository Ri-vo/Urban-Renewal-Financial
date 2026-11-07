import '../../services/review_ui/state.js';
import { createStateAdapters } from './state';
import type { LegacyState } from './state';

declare global {
  interface Window {
    ReviewState: LegacyState;
  }
}

export const reviewState = createStateAdapters(window.ReviewState);
