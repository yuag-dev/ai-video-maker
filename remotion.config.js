const path = require('path');
const {Config} = require('@remotion/cli/config');

// '@tools/...' بيشتغل من أي تصميم حتى لو جوه فولدرات
Config.overrideWebpackConfig((config) => ({
  ...config,
  resolve: {...config.resolve, alias: {...config.resolve?.alias, '@tools': path.join(process.cwd(), 'tools')}},
}));
