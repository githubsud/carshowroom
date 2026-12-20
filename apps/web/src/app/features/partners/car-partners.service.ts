import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { environment } from '../../../environments/environment';
import {
  CarPartner,
  CarPartnerBuyoutInput,
  CarPartnerInput,
  CarPartnerPosting,
  CarPartnerTerms,
  CarPartnerTxInput,
  Preview,
} from '../../core/api/api.models';
import { idempotent } from '../../shared/http-params';

/** Calls for a partner in one specific car (D-136, D-137, P-16, SHARIA R-8). */
@Injectable({ providedIn: 'root' })
export class CarPartnersService {
  private readonly http = inject(HttpClient);
  private readonly base = environment.apiBaseUrl;

  private url(vehicleId: string, path = ''): string {
    return `${this.base}/vehicles/${vehicleId}/partner${path}`;
  }

  get(vehicleId: string): Promise<CarPartner | null> {
    return firstValueFrom(this.http.get<CarPartner | null>(this.url(vehicleId)));
  }

  forPartner(partnerId: string): Promise<CarPartner[]> {
    return firstValueFrom(this.http.get<CarPartner[]>(`${this.base}/partners/${partnerId}/cars`));
  }

  add(vehicleId: string, body: CarPartnerInput): Promise<CarPartner> {
    return firstValueFrom(this.http.post<CarPartner>(this.url(vehicleId), body));
  }

  updateTerms(vehicleId: string, body: CarPartnerTerms): Promise<CarPartner> {
    return firstValueFrom(this.http.put<CarPartner>(this.url(vehicleId, '/terms'), body));
  }

  remove(vehicleId: string): Promise<void> {
    return firstValueFrom(this.http.delete<void>(this.url(vehicleId)));
  }

  previewTx(vehicleId: string, body: CarPartnerTxInput): Promise<Preview> {
    return firstValueFrom(this.http.post<Preview>(this.url(vehicleId, '/transactions/preview'), body));
  }

  recordTx(vehicleId: string, body: CarPartnerTxInput, key: string): Promise<CarPartnerPosting> {
    return firstValueFrom(
      this.http.post<CarPartnerPosting>(this.url(vehicleId, '/transactions'), body, idempotent(key)),
    );
  }

  previewBuyout(vehicleId: string, body: CarPartnerBuyoutInput): Promise<Preview> {
    return firstValueFrom(this.http.post<Preview>(this.url(vehicleId, '/buyout/preview'), body));
  }

  buyout(vehicleId: string, body: CarPartnerBuyoutInput, key: string): Promise<CarPartnerPosting> {
    return firstValueFrom(this.http.post<CarPartnerPosting>(this.url(vehicleId, '/buyout'), body, idempotent(key)));
  }
}
