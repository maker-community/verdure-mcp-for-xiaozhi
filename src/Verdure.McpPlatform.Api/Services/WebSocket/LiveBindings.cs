using Microsoft.EntityFrameworkCore;
using Verdure.McpPlatform.Infrastructure.Data;

namespace Verdure.McpPlatform.Api.Services.WebSocket;

// A socket can outlive a binding, permission or credential change on another replica.
// Resolve only the current device's authorized tools. Never fall back to startup data.
internal static class LiveBindings
{
    internal static async Task<List<McpServiceEndpoint>> ReadAsync(
        IServiceScopeFactory scopes, McpSessionConfiguration session, string? name, CancellationToken ct)
    {
        await using var scope = scopes.CreateAsyncScope();
        var db = scope.ServiceProvider.GetRequiredService<McpPlatformContext>();
        var rows = await (
            from b in db.McpServiceBindings.AsNoTracking()
            join device in db.XiaozhiMcpEndpoints on b.XiaozhiMcpEndpointId equals device.Id
            join service in db.McpServiceConfigs on b.McpServiceConfigId equals service.Id
            where device.Id == session.ServerId && device.UserId == session.UserId && device.IsEnabled
                && device.Address == session.WebSocketEndpoint && device.ConnectionType == session.ConnectionType
                && b.UserId == device.UserId && b.IsActive
                && (service.UserId == device.UserId || service.IsPublic)
            orderby b.CreatedAt, b.Id
            select new
            {
                Binding = b, service.Name, service.Endpoint, service.Protocol,
                service.AuthenticationType, service.AuthenticationConfig,
                Tools = service.Tools.Where(t => name == null || t.Name == name)
                    .Select(t => new SelectedToolInfo
                    {
                        Name = t.Name, Description = t.Description, InputSchema = t.InputSchema
                    }).ToList()
            }).ToListAsync(ct);

        var result = new List<McpServiceEndpoint>();
        foreach (var row in rows)
        {
            var selected = row.Binding.SelectedToolNames.ToHashSet(StringComparer.Ordinal);
            var tools = row.Tools.Where(t => selected.Contains(t.Name)).ToList();
            if (tools.Count == 0) continue;
            result.Add(new McpServiceEndpoint
            {
                BindingId = row.Binding.Id, ServiceName = row.Name, NodeAddress = row.Endpoint,
                Protocol = row.Protocol, AuthenticationType = row.AuthenticationType,
                AuthenticationConfig = row.AuthenticationConfig, SelectedTools = tools
            });
        }
        return result;
    }

    // Upstream initialization may take seconds. Recheck before dispatching the actual call.
    internal static async Task<bool> StillAllowedAsync(IServiceScopeFactory scopes,
        McpSessionConfiguration session, McpServiceEndpoint target, string name, CancellationToken ct)
    {
        var current = await ReadAsync(scopes, session, name, ct);
        return current.Any(s => s.BindingId == target.BindingId && s.NodeAddress == target.NodeAddress
            && s.Protocol == target.Protocol && s.AuthenticationType == target.AuthenticationType
            && s.AuthenticationConfig == target.AuthenticationConfig);
    }
}
