using Verdure.McpPlatform.Contracts.Models;

namespace Verdure.McpPlatform.Application.Services;

public sealed record RecentConnection(string Id, string Name, string Type, DateTime CreatedAt, bool Enabled, bool Online, DateTime? LastConnectedAt, int BindingCount);
public sealed record Summary(int Connections, int Bindings, int Active, List<RecentConnection> Recent);

public sealed record BindingRow(string Id, string ConnectionId, string Connection, string ServiceId,
    string Service, string? Description, bool Active, DateTime CreatedAt, string[] Selection);

public sealed record DeviceRow(string Id, string Name, string ConnectionType, string? Description,
    bool IsEnabled, bool IsConnected, DateTime CreatedAt, int BindingCount);

public interface IWorkspaceQueries
{
    Task<PagedResult<DeviceRow>> DevicesAsync(string userId, PagedRequest request, CancellationToken ct);
    Task<PagedResult<BindingRow>> BindingsAsync(string userId, string? connectionId, PagedRequest request, CancellationToken ct);
    Task<Summary> SummaryAsync(string userId, CancellationToken ct);
}

public sealed record ToolSyncReport(int Success, int Failed, string[] Names)
{
    public static string Key(string subject) => $"hub:last-sync:{subject}";
}
