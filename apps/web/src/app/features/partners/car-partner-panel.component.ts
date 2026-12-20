import { Component, computed, effect, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { TranslocoPipe, TranslocoService } from '@jsverse/transloco';
import { MessageService } from 'primeng/api';
import { ButtonModule } from 'primeng/button';
import { DialogModule } from 'primeng/dialog';
import { InputTextModule } from 'primeng/inputtext';
import { SelectModule } from 'primeng/select';
import { TableModule } from 'primeng/table';
import { TagModule } from 'primeng/tag';

import { CarPartner, CarPartnerPosting, CashAccount, Partner } from '../../core/api/api.models';
import { AppDatePipe, MoneyPipe, PercentPipe } from '../../core/format/format.service';
import { LanguageService } from '../../core/i18n/language.service';
import { CanDirective } from '../../core/permissions/can.directive';
import { TenantContextService } from '../../core/tenant/tenant-context.service';
import { ErrorMessageService } from '../../shared/error-message.service';
import { CarPartnerBuyoutDialogComponent } from './car-partner-buyout-dialog.component';
import { CarPartnerMoneyDialogComponent } from './car-partner-money-dialog.component';
import { CarPartnersService } from './car-partners.service';

const OPEN_STATUSES = ['DRAFT', 'IN_PREPARATION', 'AVAILABLE', 'RESERVED'];

/**
 * A partner in this one car (D-136, D-137): who he is, what he paid in, his share
 * of the capital, how the profit will be split and what the showroom owes him.
 */
@Component({
  selector: 'app-car-partner-panel',
  imports: [
    FormsModule,
    TranslocoPipe,
    ButtonModule,
    DialogModule,
    InputTextModule,
    SelectModule,
    TableModule,
    TagModule,
    MoneyPipe,
    PercentPipe,
    AppDatePipe,
    CanDirective,
    CarPartnerMoneyDialogComponent,
    CarPartnerBuyoutDialogComponent,
  ],
  template: `
    @if (loaded()) {
      @if (state(); as s) {
        <section class="card" data-testid="car-partner">
          <h2>{{ 'carPartners.title' | transloco }}
            <p-tag [severity]="s.status === 'ACTIVE' ? 'info' : 'secondary'"
                   [value]="'carPartners.status_' + s.status | transloco" /></h2>
          <p>
            <strong data-testid="car-partner-name">{{ name(s) }}</strong> —
            @if (s.is_trader) {
              {{ 'carPartners.trader' | transloco }}
            } @else {
              {{ 'carPartners.managementLine' | transloco: { pct: s.management_share_pct } }}
            }
          </p>
          <div class="figures">
            <div class="figure"><span>{{ 'carPartners.capital' | transloco }}</span>
              <strong data-testid="car-partner-capital">{{ s.capital | money }}</strong></div>
            @if (s.capital_ratio_pct !== null) {
              <div class="figure"><span>{{ 'carPartners.capitalShare' | transloco }}</span>
                <strong data-testid="car-partner-ratio">{{ s.capital_ratio_pct | percent }}</strong></div>
            }
            @if (s.profit_share !== null) {
              <div class="figure" [class.negative]="s.profit_share.startsWith('-')">
                <span>{{ (s.status === 'BOUGHT_OUT' ? 'carPartners.buyoutGain' : 'carPartners.profitShare') | transloco }}</span>
                <strong data-testid="car-partner-share">{{ s.profit_share | money }}</strong></div>
            }
            <div class="figure"><span>{{ 'carPartners.balance' | transloco }}</span>
              <strong data-testid="car-partner-balance">{{ s.balance | money }}</strong></div>
          </div>
          <p class="sub">{{ (s.status === 'ACTIVE' ? 'carPartners.rulesActive' : 'carPartners.rulesClosed') | transloco }}</p>
          @if (s.transactions.length > 0) {
            <p-table [value]="s.transactions" styleClass="p-datatable-sm" data-testid="car-partner-moves">
              <ng-template #body let-t>
                <tr>
                  <td>{{ t.tx_date | appDate }}<div class="sub">#{{ t.journal_entry_no }}</div></td>
                  <td>{{ 'carPartners.kind_' + t.kind | transloco }} — {{ accountName(t) }}</td>
                  <td class="num">{{ t.amount | money }}</td>
                </tr>
              </ng-template>
            </p-table>
          }
          <div class="actions" *appCan="'partner.transact'">
            @if (s.status === 'ACTIVE' && carOpen()) {
              <p-button icon="pi pi-plus" [outlined]="true" size="small" data-testid="car-partner-pay-in"
                        [label]="'carPartners.money_CONTRIBUTION' | transloco" [disabled]="accounts().length === 0"
                        (onClick)="moneyMode.set('CONTRIBUTION'); moneyOpen.set(true)" />
              <p-button icon="pi pi-pencil" [text]="true" size="small" [label]="'carPartners.editTerms' | transloco"
                        (onClick)="openTerms(s)" />
              @if (s.capital !== '0.00') {
                <p-button icon="pi pi-sign-out" [text]="true" size="small" data-testid="car-partner-buyout"
                          [label]="'carPartners.buyoutTitle' | transloco" (onClick)="buyoutOpen.set(true)" />
              } @else {
                <p-button icon="pi pi-trash" [text]="true" severity="danger" size="small"
                          [label]="'carPartners.remove' | transloco" (onClick)="remove()" />
              }
            }
            @if (s.status !== 'ACTIVE' && s.balance !== '0.00') {
              <p-button icon="pi pi-wallet" size="small" data-testid="car-partner-pay-out"
                        [label]="'carPartners.money_PAYOUT' | transloco" [disabled]="accounts().length === 0"
                        (onClick)="moneyMode.set('PAYOUT'); moneyOpen.set(true)" />
            }
          </div>
        </section>
        <app-car-partner-money-dialog [(visible)]="moneyOpen" [mode]="moneyMode()" [vehicleId]="vehicleId()"
                                      [accounts]="accounts()" [limit]="moneyLimit()" (posted)="onPosted($event)" />
        <app-car-partner-buyout-dialog [(visible)]="buyoutOpen" [vehicleId]="vehicleId()" [capital]="s.capital"
                                       (posted)="onPosted($event)" />
      } @else if (carOpen() && ownershipType() === 'OWNED') {
        <div *appCan="'partner.transact'" class="add-row">
          <p-button icon="pi pi-users" [outlined]="true" size="small" data-testid="car-partner-add"
                    [label]="'carPartners.add' | transloco" [disabled]="partners().length === 0"
                    (onClick)="openTerms(null)" />
        </div>
      }
    }

    <p-dialog [(visible)]="termsOpen" [modal]="true" [style]="{ width: 'min(480px, 96vw)' }"
              [header]="(editing() ? 'carPartners.editTerms' : 'carPartners.add') | transloco">
      <form class="dialog-fields" (ngSubmit)="saveTerms()" data-testid="car-partner-form">
        @if (!editing()) {
          <div class="field">
            <label for="cp-partner">{{ 'carPartners.partner' | transloco }}</label>
            <p-select inputId="cp-partner" name="partner" [(ngModel)]="partnerId" [options]="partnerOptions()"
                      optionLabel="label" optionValue="value" [filter]="true" [fluid]="true" />
            <small class="sub">{{ 'carPartners.partnerHint' | transloco }}</small>
          </div>
        }
        <div class="field">
          <label for="cp-type">{{ 'carPartners.type' | transloco }}</label>
          <p-select inputId="cp-type" name="type" [(ngModel)]="isTrader" [options]="typeOptions()"
                    optionLabel="label" optionValue="value" [fluid]="true" />
        </div>
        @if (!isTrader) {
          <div class="field">
            <label for="cp-pct">{{ 'carPartners.managementPct' | transloco }}</label>
            <input pInputText id="cp-pct" name="pct" inputmode="decimal" [(ngModel)]="managementPct"
                   data-testid="car-partner-pct" />
            <small class="sub">{{ 'carPartners.managementHint' | transloco }}</small>
          </div>
        }
        <div class="field">
          <label for="cp-notes">{{ 'finance.note' | transloco }}</label>
          <input pInputText id="cp-notes" name="notes" [(ngModel)]="notes" />
        </div>
        <div class="actions">
          <p-button type="button" [text]="true" [label]="'common.cancel' | transloco" (onClick)="termsOpen.set(false)" />
          <p-button type="submit" data-testid="car-partner-save" [label]="'carPartners.save' | transloco" [loading]="busy()" />
        </div>
      </form>
    </p-dialog>
  `,
  styles: `
    h2 {
      display: flex;
      gap: var(--space-2);
      align-items: center;
    }
    .actions {
      display: flex;
      flex-wrap: wrap;
      gap: var(--space-1);
      margin-block-start: var(--space-2);
    }
    .add-row {
      margin-block-end: var(--space-3);
    }
  `,
})
export class CarPartnerPanelComponent {
  private readonly api = inject(CarPartnersService);
  private readonly toast = inject(MessageService);
  private readonly transloco = inject(TranslocoService);
  private readonly errors = inject(ErrorMessageService);
  private readonly context = inject(TenantContextService);
  protected readonly language = inject(LanguageService);

  readonly vehicleId = input.required<string>();
  readonly vehicleStatus = input.required<string>();
  readonly ownershipType = input.required<string>();
  readonly accounts = input<CashAccount[]>([]);
  readonly partners = input<Partner[]>([]);
  /** The car's cost may have changed (a buyout adds to it). */
  readonly changed = output<void>();

  protected readonly state = signal<CarPartner | null>(null);
  protected readonly loaded = signal(false);
  protected readonly busy = signal(false);
  protected readonly moneyOpen = signal(false);
  protected readonly buyoutOpen = signal(false);
  protected readonly termsOpen = signal(false);
  protected readonly editing = signal(false);
  protected readonly moneyMode = signal<'CONTRIBUTION' | 'PAYOUT'>('CONTRIBUTION');
  protected partnerId = '';
  protected isTrader = false;
  protected managementPct = '0';
  protected notes = '';

  protected readonly carOpen = computed(() => OPEN_STATUSES.includes(this.vehicleStatus()));
  protected readonly partnerOptions = computed(() => this.partners().map((p) => ({ value: p.id, label: this.name(p) })));
  protected readonly typeOptions = computed(() => {
    this.language.language();
    return [
      { value: false, label: this.transloco.translate('carPartners.notTrader') },
      { value: true, label: this.transloco.translate('carPartners.trader') },
    ];
  });
  protected readonly moneyLimit = computed(() => {
    const s = this.state();
    if (!s) {
      return '0.00';
    }
    if (this.moneyMode() === 'PAYOUT') {
      return s.balance;
    }
    const rest = Number(s.purchase_price ?? '0') - Number(s.capital);
    return Math.max(rest, 0).toFixed(2);
  });

  constructor() {
    effect(() => {
      if (this.context.can('partner.view_all')) {
        void this.load(this.vehicleId());
      } else {
        this.loaded.set(false);
      }
    });
  }

  private async load(vehicleId: string): Promise<void> {
    try {
      this.state.set(await this.api.get(vehicleId));
      this.loaded.set(true);
    } catch (error) {
      this.toast.add({ severity: 'error', summary: this.errors.message(error) });
    }
  }

  protected name(item: { name_ar?: string; partner_name_ar?: string; name_en?: string | null; partner_name_en?: string | null }): string {
    const ar = item.partner_name_ar ?? item.name_ar ?? '';
    const en = item.partner_name_en ?? item.name_en ?? null;
    return this.language.language() === 'ar' ? ar : (en ?? ar);
  }

  protected accountName(t: { cash_account_name_ar: string; cash_account_name_en?: string | null }): string {
    return this.language.language() === 'ar' ? t.cash_account_name_ar : (t.cash_account_name_en ?? t.cash_account_name_ar);
  }

  protected openTerms(current: CarPartner | null): void {
    this.editing.set(current !== null);
    this.partnerId = current?.partner_id ?? '';
    this.isTrader = current?.is_trader ?? false;
    this.managementPct = String(current?.management_share_pct ?? '0');
    this.notes = current?.notes ?? '';
    this.termsOpen.set(true);
  }

  protected async saveTerms(): Promise<void> {
    const pct = this.isTrader ? '0' : this.managementPct.trim() || '0';
    if (!this.editing() && !this.partnerId) {
      return;
    }
    this.busy.set(true);
    try {
      const terms = { is_trader: this.isTrader, management_share_pct: pct, notes: this.notes.trim() || null };
      this.state.set(
        this.editing()
          ? await this.api.updateTerms(this.vehicleId(), terms)
          : await this.api.add(this.vehicleId(), { ...terms, partner_id: this.partnerId }),
      );
      this.termsOpen.set(false);
    } catch (error) {
      this.toast.add({ severity: 'error', summary: this.errors.message(error) });
    } finally {
      this.busy.set(false);
    }
  }

  protected async remove(): Promise<void> {
    try {
      await this.api.remove(this.vehicleId());
      this.state.set(null);
    } catch (error) {
      this.toast.add({ severity: 'error', summary: this.errors.message(error) });
    }
  }

  protected onPosted(result: CarPartnerPosting): void {
    this.state.set(result.document);
    this.toast.add({
      severity: 'success',
      summary: this.transloco.translate('finance.posted', { entryNo: result.journal_entries[0]?.entry_no }),
    });
    this.changed.emit();
  }
}
