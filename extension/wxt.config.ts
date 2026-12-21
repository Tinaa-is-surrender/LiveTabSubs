import { defineConfig } from 'wxt';

// Public key that fixes the extension ID. Native Messaging allows only this ID, so do not change it.
const KEY =
  'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEApnvpIbQxHyzBte2eycD/IBiy2b3o4PDQQFiyAy9iyznJOVyj4XN+Ea3xTYjk0zaHAtCZgWiIdQ5lhuQxCHHMnmr23K7DNFiWZJ6MVgcA49/DKuXd0n4E3fAXqHJKVMZWNQ67GuiuYBVcQNzCnLGs+cF+an1HvBq9URyE7m9nYutZb6tiZkodfqFwD4UQh46NhDBgBXGD0TS01jTO74xJoWLf1x/nOLNh1pX8KiqOyxUtHGCnfdhw8wkP0ZkGeYmuZjHrLHaOX/w6eWQyrkrclZU1RRyURBZ28gQ7bABnFEenpSxXyHVVQeP3lM9DEve/r47HCTq/78ul5zyeT67tXQIDAQAB';

export default defineConfig({
  manifest: ({ browser }) => ({
    name: 'LiveTabSubs',
    ...(browser === 'firefox'
      ? {
          browser_specific_settings: {
            gecko: {
              id: 'livetabsubs@livetabsubs.local', // keep in sync with $FirefoxId in helper/install.ps1
              strict_min_version: '140.0',
              data_collection_permissions: { required: ['none'] },
            },
          },
        }
      : { key: KEY }),
    description: 'Recognizes and translates tab audio on your own PC and shows it as subtitles',
    permissions: [...(browser === 'firefox' ? [] : ['tabCapture', 'offscreen']), 'storage', 'activeTab', 'scripting', 'nativeMessaging'],
    ...(browser === 'firefox' ? {} : { minimum_chrome_version: '123' }), // light-dark()
    action: { default_title: 'LiveTabSubs' },
    content_security_policy: {
      extension_pages: "script-src 'self'; object-src 'self'; connect-src 'self'",
    },
  }),
});
