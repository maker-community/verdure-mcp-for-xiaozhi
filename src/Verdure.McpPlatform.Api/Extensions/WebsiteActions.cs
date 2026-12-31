using Microsoft.Extensions.Caching.Memory;
using System.Text.Json;
using Microsoft.AspNetCore.Antiforgery;
using Microsoft.AspNetCore.Authorization;
using Verdure.McpPlatform.Api.Services;
using Verdure.McpPlatform.Api.Services.WebSocket;
using Verdure.McpPlatform.Application.Services;
using Verdure.McpPlatform.Contracts.Models;
using Verdure.McpPlatform.Contracts.Requests;

namespace Verdure.McpPlatform.Api.Extensions;

internal sealed class WebsiteActions(
    IXiaozhiMcpEndpointService connections,
    IMcpServiceConfigService services,
    IMcpServiceBindingService bindings,
    McpSessionManager sessions,
    IAuthorizationService authorization,
    IIdentityService identity,
    IAntiforgery antiforgery,
    IMemoryCache reports,
    ILogger<WebsiteActions> logger)
{
    public async Task<IResult> SubmitAsync(HttpContext http, string operation)
    {
        if (!http.Request.HasFormContentType || !await antiforgery.IsRequestValidAsync(http))
            return Results.BadRequest();
        var form = await http.Request.ReadFormAsync();
        var user = identity.GetUserIdentity();
        var id = form["id"].ToString();
        var back = Website.Local(form["back"].ToString());
        if (operation.StartsWith("admin-", StringComparison.Ordinal) &&
            !(await authorization.AuthorizeAsync(http.User, "AdminOnly")).Succeeded)
            return Results.Forbid();
        try
        {
            switch (operation)
            {
                case "connection": return await SaveConnection(form, user, id);
                case "service": return await SaveService(form, user, id);
                case "binding": return await SaveBinding(form, user, id);
                case "enable":
                    await connections.EnableAsync(id, user);
                    _ = sessions.StartSessionAsync(id);
                    break;
                case "disable":
                    await connections.DisableAsync(id, user);
                    await sessions.StopSessionAsync(id);
                    break;
                case "remove-connection":
                    await connections.DeleteAsync(id, user);
                    await sessions.StopSessionAsync(id);
                    break;
                case "remove-service":
                    await services.DeleteAsync(id, user);
                    break;
                case "sync":
                    await services.SyncToolsAsync(id, user);
                    break;
                case "activate" or "deactivate" or "remove-binding":
                    var binding = await bindings.GetByIdAsync(id, user);
                    if (binding == null) return Results.NotFound();
                    if (operation == "activate") await bindings.ActivateAsync(id, user);
                    if (operation == "deactivate") await bindings.DeactivateAsync(id, user);
                    if (operation == "remove-binding") await bindings.DeleteAsync(id, user);
                    await RefreshAsync(binding.XiaozhiMcpEndpointId, user);
                    break;
                case "admin-sync":
                    await services.AdminSyncToolsAsync(id);
                    break;
                case "admin-public":
                    await services.SetPublicAsync(id, user);
                    break;
                case "admin-private":
                    await services.SetPrivateAsync(id, user);
                    break;
                case "admin-sync-all":
                    var summary = await services.SyncAllToolsAsync();
                    reports.Set(ToolSyncReport.Key(user),
                        new ToolSyncReport(summary.SuccessCount, summary.FailedCount,
                            summary.FailedServices.Select(x => x.ServiceName).ToArray()),
                        TimeSpan.FromMinutes(5));
                    return Results.LocalRedirect("/settings?sync=latest");
                default: return Results.NotFound();
            }
            return Results.LocalRedirect(back);
        }
        catch (Exception ex) when (ex is UnauthorizedAccessException or KeyNotFoundException)
        {
            return Results.NotFound();
        }
        catch (Exception ex) when (ex is ArgumentException or FormatException)
        {
            return Results.LocalRedirect("/action-error?reason=input");
        }
        catch (Exception ex) when (!http.RequestAborted.IsCancellationRequested)
        {
            logger.LogWarning("Hub action {Operation} failed ({Kind})", operation, ex.GetType().Name);
            return Results.LocalRedirect("/action-error?reason=save");
        }
    }

    private async Task RefreshAsync(string id, string user)
    {
        if ((await connections.GetByIdAsync(id, user))?.IsEnabled == true)
            await sessions.RestartSessionAsync(id);
    }

    private static string Required(IFormCollection form, string key, int limit = 2048)
    {
        var value = form[key].ToString().Trim();
        if (value.Length == 0 || value.Length > limit || value.Any(char.IsControl))
            throw new ArgumentException(key);
        return value;
    }

    private static string Endpoint(string value, bool socket)
    {
        if (!Uri.TryCreate(value, UriKind.Absolute, out var uri) || uri.UserInfo.Length != 0 ||
            (socket ? uri.Scheme is not ("ws" or "wss") : uri.Scheme is not ("http" or "https")))
            throw new ArgumentException("endpoint");
        return value;
    }

    private async Task<IResult> SaveConnection(IFormCollection f, string user, string id)
    {
        var existing = id.Length == 0 ? null : await connections.GetByIdAsync(id, user);
        if (id.Length > 0 && existing == null) return Results.NotFound();
        var name = Required(f, "name", 100);
        var type = Required(f, "type");
        if (type is not ("xiaozhi" or "tuya")) throw new ArgumentException("type");
        var address = Endpoint(string.IsNullOrWhiteSpace(f["address"]) && existing != null
            ? existing.Address : Required(f, "address", 500), type == "xiaozhi");
        if (type == "tuya" && new Uri(address).Scheme != Uri.UriSchemeHttps)
            throw new ArgumentException("Tuya requires HTTPS");
        var access = type == "tuya" ? f["access"].ToString().Trim() : null;
        var secret = type == "tuya" ? f["secret"].ToString() : null;
        if (type == "tuya")
        {
            if (access == "") access = existing?.TuyaAccessId;
            if (string.IsNullOrWhiteSpace(access) ||
                (string.IsNullOrWhiteSpace(secret) && (existing?.ConnectionType != "tuya" ||
                existing.TuyaAccessId != access || existing.Address != address))) throw new ArgumentException("tuya");
        }
        if (existing == null)
            await connections.CreateAsync(new CreateXiaozhiMcpEndpointRequest
            {
                Name = name, Address = address, ConnectionType = type, Description = f["description"],
                TuyaAccessId = access, TuyaAccessSecret = secret
            }, user);
        else
        {
            await connections.UpdateAsync(id, new UpdateXiaozhiMcpEndpointRequest
            {
                Name = name, Address = address, ConnectionType = type, Description = f["description"],
                TuyaAccessId = access, TuyaAccessSecret = secret
            }, user);
            if (existing.IsEnabled) _ = sessions.RestartSessionAsync(id);
        }
        return Results.LocalRedirect("/connections");
    }

    private async Task<IResult> SaveService(IFormCollection f, string user, string id)
    {
        var old = id.Length == 0 ? null : await services.GetByIdAsync(id, user);
        if (id.Length > 0 && old?.UserId != user) return Results.NotFound();
        var endpoint = Endpoint(string.IsNullOrWhiteSpace(f["endpoint"]) && old != null
            ? old.Endpoint : Required(f, "endpoint"), false);
        var name = Required(f, "name", 100);
        var protocol = Required(f, "protocol");
        if (protocol is not ("streamable-http" or "sse")) throw new ArgumentException("protocol");
        var mode = Required(f, "auth");
        if (mode == "keep" && (old == null || (endpoint != old.Endpoint && !string.IsNullOrEmpty(old.AuthenticationConfig))))
            throw new ArgumentException("auth");
        var auth = mode switch
        {
            "keep" => old!.AuthenticationConfig,
            "none" => null,
            "bearer" => JsonSerializer.Serialize(new BearerTokenAuthConfig
                { Token = Required(f, "token", 16384), HeaderName = Required(f, "bearerHeader", 100) }),
            "basic" => JsonSerializer.Serialize(new BasicAuthConfig
                { Username = Required(f, "username"), Password = Required(f, "password") }),
            "apikey" => JsonSerializer.Serialize(new ApiKeyAuthConfig
                { ApiKey = Required(f, "key"), HeaderName = Required(f, "keyHeader", 100), Prefix = f["prefix"] }),
            "oauth2" => JsonSerializer.Serialize(new OAuth2AuthConfig
            {
                ClientId = Required(f, "clientId"), ClientSecret = f["clientSecret"],
                AuthorizationEndpoint = f["authorizationEndpoint"], TokenEndpoint = f["tokenEndpoint"],
                RedirectUri = f["redirect"].ToString(), Scope = f["scope"], GrantType = Required(f, "grant"),
                UsePkce = f.ContainsKey("pkce"), AccessToken = f["accessToken"], RefreshToken = f["refreshToken"]
            }),
            _ => throw new ArgumentException("auth")
        };
        var type = mode switch { "keep" => old!.AuthenticationType, "none" => null, _ => mode };
        if (old == null)
        {
            var created = await services.CreateAsync(new CreateMcpServiceConfigRequest
            {
                Name = name, Endpoint = endpoint, Description = f["description"], Protocol = protocol,
                AuthenticationType = type, AuthenticationConfig = auth
            }, user);
            id = created.Id;
        }
        else
            await services.UpdateAsync(id, new UpdateMcpServiceConfigRequest
            {
                Name = name, Endpoint = endpoint, Description = f["description"], Protocol = protocol,
                AuthenticationType = type, AuthenticationConfig = auth
            }, user);
        return Results.LocalRedirect("/mcp-services/" + Uri.EscapeDataString(id));
    }

    private async Task<IResult> SaveBinding(IFormCollection f, string user, string id)
    {
        var connection = Required(f, "connection");
        var service = Required(f, "service");
        var names = f["tools"].OfType<string>().Distinct(StringComparer.Ordinal).ToList();
        if (names.Count == 0) throw new ArgumentException("tools");
        if (id.Length == 0)
        {
            await bindings.CreateAsync(new CreateMcpServiceBindingRequest
            {
                ServerId = connection, McpServiceConfigId = service,
                Description = f["description"], SelectedToolNames = names
            }, user);
        }
        else
        {
            var current = await bindings.GetByIdAsync(id, user);
            if (current == null || current.XiaozhiMcpEndpointId != connection || current.McpServiceConfigId != service) return Results.NotFound();
            await bindings.UpdateAsync(id, new UpdateMcpServiceBindingRequest
            {
                McpServiceConfigId = service, Description = f["description"], SelectedToolNames = names
            }, user);
        }
        await RefreshAsync(connection, user);
        return Results.LocalRedirect("/connections/" + Uri.EscapeDataString(connection) + "/service-bindings");
    }
}
