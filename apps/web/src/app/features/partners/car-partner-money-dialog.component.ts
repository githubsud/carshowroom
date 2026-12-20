import { Component, inject, input, output } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { TranslocoPipe } from '@jsverse/transloco';
import { InputTextModule } from 'primeng/inputtext';
import { SelectModule } from 'primeng/select';

import { CarPartnerPosting, CarPartnerTxInput, Preview } from '../../core/api/api.models';
import { MoneyPipe } from '../../core/format/format.service';
import { MoneyInputComponent } from '../../shared/components/money-input.component';
import { PostingShellComponent } from '../../shared/components/posting-shell.component';
import { positiveMoney } from '../../shared/money-input';
import { PostingDialogBase, PostingKind } from '../finance/posting-dialog.base';
import { CarPartnersService } from './car-partners.service';

/** CONTRIBUTION: the partner pays in for his share of the car. PAYOUT: he takes money from his balance. */
@Component({
  selector: 'app-car-partner-money-dialog',
  imports: [ReactiveFormsModule, TranslocoPipe, InputTextModule, SelectModule, MoneyInputComponent, MoneyPipe, PostingShellComponent],
  template: `
    <app-posting-shell [visible]="visible()" [header]="'carPartners.money_' + mode() | transloco" [form]="form"
                       [step]="step()" [preview]="preview()" [error]="error()" [busy]="busy()"
                       [testId]="'car-partner-' + mode()" (review)="review()" (confirm)="confirm()" (back)="back()"
                       (dismiss)="visible.set(false)">
      <div class="dialog-fields" [formGroup]="form">
        <p class="owed">{{ 'carPartners.limit_' + mode() | transloco }}: <strong>{{ limit() | money }}</strong></p>
        <div class="field">
          <label for="cpm-amount">{{ 'finance.amount' | transloco }}</label>
          <app-money-input inputId="cpm-amount" formControlName="amount" data-testid="amount" />
        </div>
        <div class="field">
          <label for="cpm-cash">{{ (mode() === 'PAYOUT' ? 'finance.paidFrom' : 'finance.receivedIn') | transloco }}</label>
          <p-select inputId="cpm-cash" formControlName="cash_account_id" [options]="accountOptions()"
                    optionLabel="label" optionValue="value" [fluid]="true" />
        </div>
        <div class="row">
          <div class="field">
            <label for="cpm-date">{{ 'finance.date' | transloco }}</label>
            <input pInputText id="cpm-date" type="date" formControlName="date" />
          </div>
          <div class="field">
            <label for="cpm-note">{{ 'finance.note' | transloco }}</label>
            <input pInputText id="cpm-note" formControlName="notes" />
          </div>
        </div>
      </div>
    </app-posting-shell>
  `,
  styles: `
    .owed {
      margin: 0;
    }
  `,
})
export class CarPartnerMoneyDialogComponent extends PostingDialogBase<CarPartnerTxInput, CarPartnerPosting> {
  private readonly api = inject(CarPartnersService);

  readonly mode = input.required<'CONTRIBUTION' | 'PAYOUT'>();
  readonly vehicleId = input.required<string>();
  /** Most he can pay in (what the car costs beyond his capital) or take out (his balance). */
  readonly limit = input.required<string>();
  readonly posted = output<CarPartnerPosting>();

  readonly kind: PostingKind = 'carPartner';
  readonly dateControl = 'date';
  readonly noteControl = 'notes';
  readonly form = inject(NonNullableFormBuilder).group({
    amount: ['', [Validators.required, positiveMoney]],
    cash_account_id: ['', Validators.required],
    date: ['', Validators.required],
    notes: [''],
  });

  protected reset(): void {
    this.form.reset({
      amount: this.mode() === 'PAYOUT' ? this.limit() : '',
      cash_account_id: this.defaultAccountId(),
      date: this.format.todayIso(),
      notes: '',
    });
  }

  protected body(): CarPartnerTxInput {
    const v = this.form.getRawValue();
    return {
      kind: this.mode(),
      tx_date: v.date,
      amount: v.amount,
      cash_account_id: v.cash_account_id,
      notes: v.notes.trim() || null,
    };
  }

  protected previewCall(body: CarPartnerTxInput): Promise<Preview> {
    return this.api.previewTx(this.vehicleId(), body);
  }

  protected postCall(body: CarPartnerTxInput, key: string): Promise<CarPartnerPosting> {
    return this.api.recordTx(this.vehicleId(), body, key);
  }

  protected emitPosted(result: CarPartnerPosting): void {
    this.posted.emit(result);
  }
}
