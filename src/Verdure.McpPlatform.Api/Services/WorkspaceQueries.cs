using Verdure.McpPlatform.Contracts.Models;
using Microsoft.EntityFrameworkCore;
using Verdure.McpPlatform.Application.Services;
using Verdure.McpPlatform.Infrastructure.Data;

namespace Verdure.McpPlatform.Api.Services;

internal sealed class WorkspaceQueries(McpPlatformContext db) : IWorkspaceQueries
{
    public async Task<PagedResult<DeviceRow>> DevicesAsync(string userId, PagedRequest request, CancellationToken ct)
    {
        var query = db.XiaozhiMcpEndpoints.AsNoTracking().Where(c => c.UserId == userId);
        if (request.SearchTerm is { Length: > 0 } term)
        {
            var key = term.ToLowerInvariant();
            query = query.Where(c => c.Name.ToLower().Contains(key) ||
                (c.Description != null && c.Description.ToLower().Contains(key)));
        }
        var count = await query.CountAsync(ct);
        var asc = request.SortOrder == "asc";
        var ordered = request.SortBy switch
        {
            "Name" => asc ? query.OrderBy(c => c.Name) : query.OrderByDescending(c => c.Name),
            "Address" => asc ? query.OrderBy(c => c.Address) : query.OrderByDescending(c => c.Address),
            "Status" => asc ? query.OrderBy(c => c.IsEnabled).ThenBy(c => c.IsConnected)
                : query.OrderByDescending(c => c.IsEnabled).ThenByDescending(c => c.IsConnected),
            _ => asc ? query.OrderBy(c => c.CreatedAt) : query.OrderByDescending(c => c.CreatedAt)
        };
        var rows = await ordered.ThenBy(c => c.Id)
            .Skip(request.GetSkip()).Take(request.GetSafePageSize())
            .Select(c => new DeviceRow(c.Id, c.Name, c.ConnectionType, c.Description,
                c.IsEnabled, c.IsConnected, c.CreatedAt, c.ServiceBindings.Count)).ToListAsync(ct);
        return PagedResult<DeviceRow>.Create(rows, count, request.GetSafePage(), request.GetSafePageSize());
    }

    public async Task<PagedResult<BindingRow>> BindingsAsync(string userId, string? connectionId, PagedRequest request, CancellationToken ct)
    {
        var query = from b in db.McpServiceBindings.AsNoTracking()
                    join c in db.XiaozhiMcpEndpoints on b.XiaozhiMcpEndpointId equals c.Id
                    join service in db.McpServiceConfigs on b.McpServiceConfigId equals service.Id into services
                    from s in services.DefaultIfEmpty()
                    where c.UserId == userId && b.UserId == userId
                    select new { Binding = b, Connection = c.Name,
                        Service = s != null && (s.IsPublic || s.UserId == userId) ? s.Name : "" };
        if (!string.IsNullOrWhiteSpace(connectionId))
            query = query.Where(x => x.Binding.XiaozhiMcpEndpointId == connectionId);
        if (request.SearchTerm is { Length: > 0 } term)
            query = query.Where(x => x.Connection.Contains(term) || x.Service.Contains(term) ||
                (x.Binding.Description != null && x.Binding.Description.Contains(term)));
        var count = await query.CountAsync(ct);
        var asc = request.SortOrder == "asc";
        var ordered = request.SortBy switch
        {
            "Name" => asc ? query.OrderBy(x => x.Service) : query.OrderByDescending(x => x.Service),
            "Status" => asc ? query.OrderBy(x => x.Binding.IsActive) : query.OrderByDescending(x => x.Binding.IsActive),
            _ => asc ? query.OrderBy(x => x.Binding.CreatedAt) : query.OrderByDescending(x => x.Binding.CreatedAt)
        };
        var rows = await ordered.ThenBy(x => x.Binding.Id)
            .Skip(request.GetSkip()).Take(request.GetSafePageSize()).ToListAsync(ct);
        return PagedResult<BindingRow>.Create(rows.Select(x => new BindingRow(x.Binding.Id,
            x.Binding.XiaozhiMcpEndpointId, x.Connection, x.Binding.McpServiceConfigId, x.Service,
            x.Binding.Description, x.Binding.IsActive, x.Binding.CreatedAt, x.Binding.SelectedToolNames.ToArray())),
            count, request.GetSafePage(), request.GetSafePageSize());
    }

    public async Task<Summary> SummaryAsync(string userId, CancellationToken ct)
    {
        var connections = db.XiaozhiMcpEndpoints.AsNoTracking().Where(s => s.UserId == userId);
        var count = await connections.CountAsync(ct);
        var totals = await db.McpServiceBindings.AsNoTracking().Where(b => b.UserId == userId)
            .GroupBy(b => b.UserId).Select(g => new { Total = g.Count(), Active = g.Count(b => b.IsActive) })
            .SingleOrDefaultAsync(ct);
        var recent = await connections.OrderByDescending(s => s.CreatedAt).ThenBy(s => s.Id).Take(5)
            .Select(s => new RecentConnection(s.Id, s.Name, s.ConnectionType, s.CreatedAt, s.IsEnabled, s.IsConnected, s.LastConnectedAt, s.ServiceBindings.Count(b => b.UserId == userId))).ToListAsync(ct);
        return new(count, totals?.Total ?? 0, totals?.Active ?? 0, recent);
    }
}
