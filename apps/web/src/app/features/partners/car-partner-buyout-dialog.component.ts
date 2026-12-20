import { Component, inject, input, output } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { TranslocoPipe } from '@jsverse/transloco';
import { InputTextModule } from 'primeng/inputtext';

import { CarPartnerBuyoutInput, CarPartnerPosting, Preview } from '../../core/api/api.models';
import { MoneyPipe } from '../../core/format/format.service';
import { MoneyInputComponent } from '../../shared/components/money-input.component';
import { PostingShellComponent } from '../../shared/components/posting-shell.component';
import { PostingDialogBase, PostingKind } from '../finance/posting-dialog.base';
import { CarPartnersService } from './car-partners.service';

/**
 * SHARIA R-8: before an installment sale the showroom buys the partner's share of
 * the car for an agreed price; the price becomes his balance.
 */
@Component({
  selector: 'app-car-partner-buyout-dialog',
  imports: [ReactiveFormsModule, TranslocoPipe, InputTextModule, MoneyInputComponent, MoneyPipe, PostingShellComponent],
  template: `
    <app-posting-shell [visible]="visible()" [header]="'carPartners.buyoutTitle' | transloco" [form]="form"
                       [step]="step()" [preview]="preview()" [error]="error()" [busy]="busy()"
                       testId="car-partner-buyout" (review)="review()" (confirm)="confirm()" (back)="back()"
                       (dismiss)="visible.set(false)">
      <div class="dialog-fields" [formGroup]="form">
        <p class="hint">{{ 'carPartners.buyoutHint' | transloco }}</p>
        <p class="hint">{{ 'carPartners.capital' | transloco }}: <strong>{{ capital() | money }}</strong></p>
        <div class="field">
          <label for="cpb-price">{{ 'carPartners.buyoutPrice' | transloco }}</label>
          <app-money-input inputId="cpb-price" formControlName="price" data-testid="buyout-price" />
        </div>
        <div class="row">
          <div class="field">
            <label for="cpb-date">{{ 'finance.date' | transloco }}</label>
            <input pInputText id="cpb-date" type="date" formControlName="date" />
          </div>
          <div class="field">
            <label for="cpb-note">{{ 'finance.note' | transloco }}</label>
            <input pInputText id="cpb-note" formControlName="notes" />
          </div>
        </div>
      </div>
    </app-posting-shell>
  `,
  styles: `
    .hint {
      margin: 0;
    }
  `,
})
export class CarPartnerBuyoutDialogComponent extends PostingDialogBase<CarPartnerBuyoutInput, CarPartnerPosting> {
  private readonly api = inject(CarPartnersService);

  readonly vehicleId = input.required<string>();
  readonly capital = input.required<string>();
  readonly posted = output<CarPartnerPosting>();

  readonly kind: PostingKind = 'carPartner';
  readonly dateControl = 'date';
  readonly noteControl = 'notes';
  readonly form = inject(NonNullableFormBuilder).group({
    price: ['', Validators.required],
    date: ['', Validators.required],
    notes: [''],
  });

  protected reset(): void {
    this.form.reset({ price: this.capital(), date: this.format.todayIso(), notes: '' });
  }

  protected body(): CarPartnerBuyoutInput {
    const v = this.form.getRawValue();
    return { buyout_date: v.date, price: v.price, notes: v.notes.trim() || null };
  }

  protected previewCall(body: CarPartnerBuyoutInput): Promise<Preview> {
    return this.api.previewBuyout(this.vehicleId(), body);
  }

  protected postCall(body: CarPartnerBuyoutInput, key: string): Promise<CarPartnerPosting> {
    return this.api.buyout(this.vehicleId(), body, key);
  }

  protected emitPosted(result: CarPartnerPosting): void {
    this.posted.emit(result);
  }
}
