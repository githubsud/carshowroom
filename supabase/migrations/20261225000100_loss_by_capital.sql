-- =============================================================================
-- A period's net loss is split by the partners' capital, not by the agreed
-- profit percentages (SHARIA R-1, D-140). Each distribution records the basis
-- it used; the ones already posted used the ownership percentages.
-- =============================================================================
alter table public.profit_distributions
  add column split_basis text not null default 'OWNERSHIP' check (split_basis in ('OWNERSHIP', 'CAPITAL'));

-- Per-car splits are provisional until the close corrects a net loss by capital.
-- Carrying the loss forward would skip that correction, so the two never go together.
alter table public.tenant_settings
  add constraint tenant_settings_loss_by_capital
  check (not (profit_policy = 'PER_CAR' and loss_handling = 'CARRY_FORWARD'));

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
