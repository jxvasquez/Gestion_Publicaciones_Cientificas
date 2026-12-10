import { Injectable, inject } from '@angular/core';

import { ManuscriptService } from '../../../core/services/manuscript.service';
import {
  ManuscriptListParams,
  ManuscriptPayload,
} from '../models/manuscript.models';

/**
 * Fachada del slice Author. Centraliza el acceso a manuscritos del autor
 * para que las páginas smart no dependan directamente de servicios core.
 */
@Injectable({ providedIn: 'root' })
export class AuthorManuscriptService {
  private readonly api = inject(ManuscriptService);

  list(params: ManuscriptListParams = {}) {
    return this.api.list(params);
  }

  get(id: string) {
    return this.api.get(id);
  }

  create(payload: ManuscriptPayload) {
    return this.api.create(payload);
  }

  update(id: string, payload: Partial<ManuscriptPayload>, etag: string) {
    return this.api.update(id, payload, etag);
  }
}
