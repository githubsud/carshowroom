-- Car partners (D-136, D-137, P-16): the two accounts exist for every showroom,
-- one partner per car, a trader has no management share, and the tables are
-- locked down like the rest.
begin;
set local search_path = public, extensions;
select plan(8);

insert into public.tenants (id, name_ar, country_code, currency_code, timezone) values
  ('f4000000-0000-0000-0000-0000000000aa', 'معرض الشركاء', 'EG', 'EGP', 'Africa/Cairo');

select is(
  (select count(*)::int from public.ledger_accounts
    where tenant_id = 'f4000000-0000-0000-0000-0000000000aa'
      and system_key in ('CAR_PARTNER_BALANCE', 'CAR_PARTNER_PROFIT_SHARE')),
  2, 'a new showroom gets accounts 2610 and 5100'
);
select is(
  (select count(*)::int from public.tenants t
    where not exists (select 1 from public.ledger_accounts a
                       where a.tenant_id = t.id and a.system_key = 'CAR_PARTNER_BALANCE')),
  0, 'every existing showroom has account 2610'
);
select is(
  (select subledger from public.ledger_accounts
    where tenant_id = 'f4000000-0000-0000-0000-0000000000aa' and system_key = 'CAR_PARTNER_BALANCE'),
  'PARTNER', '2610 is kept per partner'
);

insert into public.partners (id, tenant_id, name_ar) values
  ('f4b00000-0000-0000-0000-000000000001', 'f4000000-0000-0000-0000-0000000000aa', 'شريك');
insert into public.vehicles (id, tenant_id, make, model, year, ownership_type) values
  ('f4e00000-0000-0000-0000-000000000001', 'f4000000-0000-0000-0000-0000000000aa', 'Nissan', 'Patrol', 2021, 'OWNED');
insert into public.vehicle_partners (tenant_id, vehicle_id, partner_id, management_share_pct) values
  ('f4000000-0000-0000-0000-0000000000aa', 'f4e00000-0000-0000-0000-000000000001',
   'f4b00000-0000-0000-0000-000000000001', 10);

select throws_ok(
  $$ insert into public.vehicle_partners (tenant_id, vehicle_id, partner_id) values
       ('f4000000-0000-0000-0000-0000000000aa', 'f4e00000-0000-0000-0000-000000000001',
        'f4b00000-0000-0000-0000-000000000001') $$,
  '23505', null, 'one partner per car'
);
select throws_ok(
  $$ update public.vehicle_partners set is_trader = true
      where vehicle_id = 'f4e00000-0000-0000-0000-000000000001' $$,
  '23514', null, 'a trader partner cannot have a management share'
);
select throws_ok(
  $$ update public.vehicle_partners set management_share_pct = 100
      where vehicle_id = 'f4e00000-0000-0000-0000-000000000001' $$,
  '23514', null, 'the management share is below 100%'
);

select ok(
  (select relrowsecurity from pg_class where oid = 'public.vehicle_partners'::regclass)
  and (select relrowsecurity from pg_class where oid = 'public.vehicle_partner_transactions'::regclass),
  'row level security is on for both tables'
);
select ok(
  not has_table_privilege('authenticated', 'public.vehicle_partners', 'INSERT')
  and not has_table_privilege('anon', 'public.vehicle_partner_transactions', 'SELECT'),
  'the browser cannot write car partners and anonymous users cannot read them'
);

select * from finish();
rollback;
