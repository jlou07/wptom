// ──────────────────────────────────────────────────────────────────────────
// wptom – All Azure resources (resource-group scope)
// Provisioned by azd via main.bicep
// ──────────────────────────────────────────────────────────────────────────

param location string
param environmentName string

var resourceToken = uniqueString(resourceGroup().id)

// ── Log Analytics ────────────────────────────────────────────────────────
resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-${environmentName}'
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

// ── Container Registry ──────────────────────────────────────────────────
resource containerRegistry 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: 'cr${resourceToken}'
  location: location
  sku: { name: 'Basic' }
  properties: {
    adminUserEnabled: true // used by azd to push & pull images
  }
}

// ── Container App Environment ───────────────────────────────────────────
resource containerAppEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-${environmentName}'
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logAnalytics.properties.customerId
        sharedKey: logAnalytics.listKeys().primarySharedAccessKey
      }
    }
  }
}

// ── Container App ───────────────────────────────────────────────────────
// The 'azd-service-name' tag tells azd which service maps to this app.
// On first deploy, the placeholder image is used; azd replaces it after
// building and pushing the real image.
resource containerApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'ca-${environmentName}'
  location: location
  tags: {
    'azd-service-name': 'web'
    'azd-env-name': environmentName
  }
  properties: {
    managedEnvironmentId: containerAppEnv.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8000
        transport: 'http'
        allowInsecure: false
      }
      registries: [
        {
          server: containerRegistry.properties.loginServer
          username: containerRegistry.listCredentials().username
          passwordSecretRef: 'registry-password'
        }
      ]
      secrets: [
        {
          name: 'registry-password'
          value: containerRegistry.listCredentials().passwords[0].value
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'wptom'
          // Placeholder — azd replaces this after docker build + push
          image: 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'
          env: [
            { name: 'PORT', value: '8000' }
          ]
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 2
      }
    }
  }
}

// ── Outputs ─────────────────────────────────────────────────────────────
output registryLoginServer string = containerRegistry.properties.loginServer
output registryName string = containerRegistry.name
output containerAppFqdn string = containerApp.properties.configuration.ingress.fqdn
