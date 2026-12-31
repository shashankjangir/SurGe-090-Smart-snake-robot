'use strict';

// Requests for environments and learned policies.
const Gen3Physics = {
  environments: () => api('environments', undefined, 'GET'),
  scene: () => api('simulation/scene', undefined, 'GET'),
  setEnvironment: selection => api('simulation/environment', selection),
  policies: signal => api('ml/policies', undefined, 'GET', signal),
  cases: name => api(`ml/policies/${encodeURIComponent(name)}/cases`, undefined, 'GET'),
  train: settings => api('ml/policy/train', settings),
  trainingView: after => api(`ml/policy/view?after=${after}`, undefined, 'GET'),
  setTrainingView: change => api('ml/policy/view', change),
  trainingScene: ({name, difficulty, seed}) => api(`ml/policy/scene?${new URLSearchParams({name, difficulty, seed})}`, undefined, 'GET'),
  stopTraining: () => api('ml/policy/stop', {}),
};
