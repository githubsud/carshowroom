-- =============================================================================
-- Car partners: an outside partner who pays part of one specific car
-- (pilot answer Q-44, 2026-12-20). Design: DECISIONS D-136, D-137;
-- ACCOUNTING P-16 (approved 2026-12-20); SHARIA S-5, R-5, R-8.
-- =============================================================================

-- Accounts (P-16).
insert into public.coa_template (code, parent_code, name_ar, name_en, type, normal_side, is_postable, subledger, system_key)
values
  ('2610', '2000', 'أرصدة شركاء السيارات', 'Car partners'' balances', 'LIABILITY', 'CREDIT', true, 'PARTNER',
   'CAR_PARTNER_BALANCE'),
  ('5100', null, 'نصيب شركاء السيارات من الربح', 'Car partners'' share of profit', 'EXPENSE', 'DEBIT', true, 'VEHICLE',
   'CAR_PARTNER_PROFIT_SHARE')
on conflict do nothing;

insert into public.ledger_accounts
  (tenant_id, code, parent_id, name_ar, name_en, type, normal_side, is_postable, is_system, subledger, system_key)
select t.id, '2610', parent.id, 'أرصدة شركاء السيارات', 'Car partners'' balances', 'LIABILITY', 'CREDIT', true, true,
       'PARTNER', 'CAR_PARTNER_BALANCE'
  from public.tenants t
  join public.ledger_accounts parent on parent.tenant_id = t.id and parent.code = '2000'
 where not exists (select 1 from public.ledger_accounts a where a.tenant_id = t.id and a.system_key = 'CAR_PARTNER_BALANCE');

insert into public.ledger_accounts
  (tenant_id, code, parent_id, name_ar, name_en, type, normal_side, is_postable, is_system, subledger, system_key)
select t.id, '5100', null, 'نصيب شركاء السيارات من الربح', 'Car partners'' share of profit', 'EXPENSE', 'DEBIT', true,
       true, 'VEHICLE', 'CAR_PARTNER_PROFIT_SHARE'
  from public.tenants t
 where not exists (
   select 1 from public.ledger_accounts a where a.tenant_id = t.id and a.system_key = 'CAR_PARTNER_PROFIT_SHARE');

-- -----------------------------------------------------------------------------
-- One outside partner per car at most (D-136).
-- ACTIVE: the partner owns part of the car. SETTLED: the car was sold for cash
-- and his capital and share are on his balance. BOUGHT_OUT: the showroom bought
-- his share before an installment sale (SHARIA R-8).
-- -----------------------------------------------------------------------------
create table public.vehicle_partners (
  id                    uuid primary key default gen_random_uuid(),
  tenant_id             uuid not null references public.tenants (id),
  vehicle_id            uuid not null,
  partner_id            uuid not null,
  is_trader             boolean not null default false,
  management_share_pct  numeric(5, 2) not null default 0 check (management_share_pct >= 0 and management_share_pct < 100),
  status                text not null default 'ACTIVE' check (status in ('ACTIVE', 'SETTLED', 'BOUGHT_OUT')),
  sale_id               uuid,
  capital_at_close      numeric(18, 2),
  car_cost_at_close     numeric(18, 2),
  profit_share          numeric(18, 2),
  close_entry_id        uuid,
  closed_on             date,
  notes                 text,
  created_at            timestamptz not null default now(),
  created_by            uuid,
  updated_at            timestamptz not null default now(),
  updated_by            uuid,
  unique (tenant_id, id),
  foreign key (tenant_id, vehicle_id) references public.vehicles (tenant_id, id),
  foreign key (tenant_id, partner_id) references public.partners (tenant_id, id),
  foreign key (tenant_id, sale_id) references public.sales (tenant_id, id),
  foreign key (tenant_id, close_entry_id) references public.journal_entries (tenant_id, id),
  -- A trader splits the profit by the shares only (D-136).
  check (not is_trader or management_share_pct = 0)
);
create unique index vehicle_partners_vehicle_idx on public.vehicle_partners (tenant_id, vehicle_id);
create index vehicle_partners_partner_idx on public.vehicle_partners (tenant_id, partner_id);

-- Money the partner pays in (CONTRIBUTION) or takes out (PAYOUT).
create table public.vehicle_partner_transactions (
  id                 uuid primary key default gen_random_uuid(),
  tenant_id          uuid not null references public.tenants (id),
  vehicle_partner_id uuid not null,
  kind               text not null check (kind in ('CONTRIBUTION', 'PAYOUT')),
  tx_date            date not null,
  amount             numeric(18, 2) not null check (amount > 0),
  cash_account_id    uuid not null,
  notes              text,
  journal_entry_id   uuid not null,
  created_at         timestamptz not null default now(),
  created_by         uuid,
  unique (tenant_id, id),
  foreign key (tenant_id, vehicle_partner_id) references public.vehicle_partners (tenant_id, id),
  foreign key (tenant_id, cash_account_id) references public.cash_accounts (tenant_id, id),
  foreign key (tenant_id, journal_entry_id) references public.journal_entries (tenant_id, id)
);
create index vehicle_partner_transactions_idx on public.vehicle_partner_transactions (tenant_id, vehicle_partner_id);

-- -----------------------------------------------------------------------------
-- Security.
-- -----------------------------------------------------------------------------
call private.secure_table('public.vehicle_partners');
call private.secure_table('public.vehicle_partner_transactions', p_touch => false);

do $$
declare
  t text;
begin
  foreach t in array array['vehicle_partners', 'vehicle_partner_transactions']
  loop
    execute format(
      'create policy %I on public.%I for all to app_api
         using (tenant_id = (select private.current_tenant_id()))
         with check (tenant_id = (select private.current_tenant_id()))',
      t || '_api', t);
  end loop;
end;
$$;

create policy vehicle_partners_read on public.vehicle_partners for select to authenticated
  using (tenant_id = any ((select private.tenants_with_permission('partner.view_all'))::uuid[]));
create policy vehicle_partner_transactions_read on public.vehicle_partner_transactions for select to authenticated
  using (tenant_id = any ((select private.tenants_with_permission('partner.view_all'))::uuid[]));

-- -----------------------------------------------------------------------------
-- Grants (every migration ends with the full set).
-- -----------------------------------------------------------------------------
revoke execute on all routines in schema private from public, anon, authenticated, service_role;
grant execute on function
  private.current_tenant_id(), private.current_user_id(), private.current_actor_id(),
  private.my_tenant_ids(), private.tenants_with_permission(text), private.is_member(uuid),
  private.has_permission(uuid, text), private.has_any_permission(uuid, text[]),
  private.my_partner_id(uuid), private.is_platform_admin(), private.tenant_writable(uuid),
  private.feature_enabled(uuid, text)
  to authenticated, app_api;
grant execute on function private.active_tenant_ids(), private.paper_transition_allowed(text, text, text),
  private.match_request(uuid), private.support_granted(uuid), private.create_tenant(uuid, text, text, text),
  private.user_is_platform_admin(uuid), private.platform_tenants(),
  private.platform_update_tenant(uuid, text, text, text, timestamptz), private.user_has_mfa(uuid),
  private.user_owned_tenants(uuid)
  to app_api;
