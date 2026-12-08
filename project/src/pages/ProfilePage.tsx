import type { PageProps } from './types';
import { SettingsPage } from './SettingsPage';

/**
 * ProfilePage delegates cleanly to the unified SettingsPage (which defaults to the
 * "My Account" tab with full profile, avatar upload, language switcher, and password management).
 */
export function ProfilePage(props: PageProps) {
  return <SettingsPage {...props} />;
}
