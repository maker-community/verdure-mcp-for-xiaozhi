using System.Security.Claims;
using Microsoft.Extensions.Caching.Memory;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.AspNetCore.Authentication.OpenIdConnect;
using Microsoft.AspNetCore.DataProtection;
using Microsoft.Extensions.Options;
using Microsoft.IdentityModel.JsonWebTokens;
using Microsoft.IdentityModel.Protocols.OpenIdConnect;
using Verdure.McpPlatform.Api.Services;
using Verdure.McpPlatform.Api.Settings;

namespace Verdure.McpPlatform.Api.Extensions;

internal static class SiteIdentity
{
    private const string LogoutKey = "hub.logout";
    private const string Session = "HubSession";
    private const string Provider = "HubOidc";
    private const string Selector = "HubSelector";

    public static void AddSiteIdentity(this WebApplicationBuilder builder)
    {
        var services = builder.Services;
        var oidc = builder.Configuration.GetRequiredSection("Oidc").Get<OidcSettings>()!;
        var protection = services.AddDataProtection().SetApplicationName("Verdure.McpPlatform");
        if (builder.Configuration["KeysDirectory"] is { Length: > 0 } keys)
            protection.PersistKeysToFileSystem(new DirectoryInfo(keys));
        services.AddCascadingAuthenticationState();
        services.AddAuthentication(o =>
        {
            o.DefaultScheme = o.DefaultAuthenticateScheme = o.DefaultChallengeScheme = Selector;
            o.DefaultForbidScheme = Selector;
        })
        .AddPolicyScheme(Selector, Selector, o =>
        {
            o.ForwardDefaultSelector = ctx => ctx.GetEndpoint()?.Metadata.GetMetadata<WebsiteEndpoint>() != null
                ? Session : JwtBearerDefaults.AuthenticationScheme;
        })
        .AddCookie(Session, o =>
        {
            o.Cookie.Name = "Verdure.Hub.Session";
            o.Cookie.HttpOnly = true;
            o.Cookie.SecurePolicy = oidc.RequireHttpsMetadata ? CookieSecurePolicy.Always : CookieSecurePolicy.SameAsRequest;
            o.Cookie.SameSite = SameSiteMode.Lax;
            o.LoginPath = "/login";
            o.ExpireTimeSpan = TimeSpan.FromMinutes(30);
            o.SlidingExpiration = false;
            o.Events.OnRedirectToAccessDenied = c => { c.Response.StatusCode = 403; return Task.CompletedTask; };
            o.Events.OnRedirectToLogin = c =>
            {
                if (HttpMethods.IsGet(c.Request.Method))
                    c.Response.Redirect("/login?returnUrl=" + Uri.EscapeDataString(c.Request.Path + c.Request.QueryString));
                else c.Response.StatusCode = 401;
                return Task.CompletedTask;
            };
        })
        .AddOpenIdConnect(Provider, o =>
        {
            o.SignInScheme = Session;
            o.Authority = oidc.GetIssuerUrl();
            o.ClientId = oidc.ClientId;
            o.ClientSecret = builder.Configuration["Oidc:ClientSecret"];
            o.ResponseType = OpenIdConnectResponseType.Code;
            o.ResponseMode = OpenIdConnectResponseMode.Query;
            o.UsePkce = true;
            var legacy = builder.Configuration.GetValue<bool>("Oidc:LegacyCallbacks");
            o.CallbackPath = legacy ? "/authentication/login-callback" : "/signin-oidc";
            o.SignedOutCallbackPath = "/signout-callback-oidc";
            o.MapInboundClaims = false;
            o.RequireHttpsMetadata = oidc.RequireHttpsMetadata;
            o.SaveTokens = false;
            o.Scope.Add("email");
            o.NonceCookie.Name = ".Verdure.Hub.Nonce.";
            o.CorrelationCookie.Name = ".Verdure.Hub.Correlation.";
            if (!oidc.RequireHttpsMetadata && Uri.TryCreate(o.Authority, UriKind.Absolute, out var authority) && (authority.IsLoopback || authority.Host == "keycloak.localhost"))
            {
                o.NonceCookie.SameSite = o.CorrelationCookie.SameSite = SameSiteMode.Lax;
                o.NonceCookie.SecurePolicy = o.CorrelationCookie.SecurePolicy = CookieSecurePolicy.SameAsRequest;
            }
            o.Events.OnTokenValidated = SyncAsync;
            o.Events.OnRedirectToIdentityProviderForSignOut = async context =>
            {
                var message = context.ProtocolMessage;
                message.ClientId = context.Options.ClientId;
                // The existing public client registers the bare origin, without a trailing slash.
                if (legacy)
                    message.PostLogoutRedirectUri = $"{context.Request.Scheme}://{context.Request.Host}";
                // Old sessions and cache misses fall back to Keycloak's confirmation page.
                var key = context.HttpContext.User.FindFirstValue(LogoutKey);
                var cache = context.HttpContext.RequestServices.GetRequiredService<IMemoryCache>();
                if (key == null || !cache.TryGetValue<string>(key, out var hint) || string.IsNullOrEmpty(hint))
                    return;
                cache.Remove(key);
                if (string.IsNullOrEmpty(message.IssuerAddress))
                    throw new InvalidOperationException("Missing OIDC end session endpoint");
                // Use POST for sign-out only. Never put the ID token in URLs or redirect state.
                message.IdTokenHint = hint;
                if (!legacy)
                    message.State = context.Options.StateDataFormat.Protect(context.Properties);
                context.HandleResponse();
                // The cookie handler can set a 302 first. A redirect would skip the form POST.
                context.Response.StatusCode = StatusCodes.Status200OK;
                context.Response.Headers.Remove("Location");
                context.Response.ContentType = "text/html;charset=UTF-8";
                context.Response.Headers.CacheControl = "no-store";
                context.Response.Headers["Referrer-Policy"] = "no-referrer";
                await context.Response.WriteAsync(message.BuildFormPost(), context.HttpContext.RequestAborted);
            };
            o.Events.OnRemoteFailure = ctx =>
            {
                ctx.HandleResponse();
                ctx.Response.Redirect("/authentication/login-failed");
                return Task.CompletedTask;
            };
        });
    }

    // Authenticate the access token using the same signing keys, issuer, audience and role rules as the API.
    private static async Task SyncAsync(Microsoft.AspNetCore.Authentication.OpenIdConnect.TokenValidatedContext context)
    {
        var services = context.HttpContext.RequestServices;
        var ct = context.HttpContext.RequestAborted;
        var jwt = services.GetRequiredService<IOptionsMonitor<JwtBearerOptions>>().Get(JwtBearerDefaults.AuthenticationScheme);
        var parameters = jwt.TokenValidationParameters.Clone();
        var meta = await jwt.ConfigurationManager!.GetConfigurationAsync(ct);
        parameters.IssuerSigningKeys = meta.SigningKeys;
        var result = await new JsonWebTokenHandler { MapInboundClaims = false }
            .ValidateTokenAsync(context.TokenEndpointResponse?.AccessToken, parameters);
        var sub = context.Principal?.FindFirstValue("sub");
        if (!result.IsValid || string.IsNullOrEmpty(sub) || result.ClaimsIdentity.FindFirst("sub")?.Value != sub
            || result.ClaimsIdentity.FindFirst("azp")?.Value != context.Options.ClientId)
        {
            context.Fail("Cannot verify hub identity");
            return;
        }
        var access = result.ClaimsIdentity;
        var principal = new ClaimsPrincipal(access);
        var sync = await services.GetRequiredService<IUserSyncService>().SyncUserFromJwtClaimsAsync(principal, ct);
        if (!sync.Success) { context.Fail("Account sync failed"); return; }
        AuthenticationExtensions.MapRoles(access, context.Options.ClientId!, services.GetRequiredService<ILogger<Program>>());
        var session = new ClaimsIdentity(Session);
        session.AddClaim(new Claim(ClaimTypes.NameIdentifier, sub));
        session.AddClaim(new Claim(ClaimTypes.Name, principal.FindFirstValue("preferred_username") ?? sub));
        foreach (var claim in access.Claims.Where(c => c.Type == "email" || c.Type == ClaimTypes.Role))
            session.AddClaim(claim);
        if (context.TokenEndpointResponse?.IdToken is { Length: > 0 } idToken)
        {
            var key = $"hub:logout:{Guid.NewGuid():N}";
            session.AddClaim(new Claim(LogoutKey, key));
            services.GetRequiredService<IMemoryCache>().Set(key, idToken,
                new[] { DateTimeOffset.UtcNow.AddMinutes(30), new DateTimeOffset(result.SecurityToken.ValidTo) }.Min());
        }
        context.Principal = new ClaimsPrincipal(session);
        context.Properties!.ExpiresUtc = new[] { DateTimeOffset.UtcNow.AddMinutes(30), new DateTimeOffset(result.SecurityToken.ValidTo) }.Min();
    }

    public sealed class WebsiteEndpoint { }

    public static void MapIdentity(this WebApplication app)
    {
        app.MapGet("/login", (string? returnUrl) => Results.Challenge(
            new AuthenticationProperties { RedirectUri = Website.Local(returnUrl ?? "/dashboard") }, [Provider]))
            .WithMetadata(new WebsiteEndpoint());
        app.MapGet("/authentication/{action}", (string action, string? returnUrl) => action switch
        {
            "login" => Results.LocalRedirect("/login?returnUrl=" + Uri.EscapeDataString(Website.Local(returnUrl ?? "/dashboard"))),
            "logout" => Results.LocalRedirect("/logout"),
            "logout-callback" or "logout-succeeded" => Results.LocalRedirect("/"),
            "login-callback" or "login-failed" or "logout-failed" => Results.LocalRedirect("/session-error"),
            _ => Results.NotFound() as IResult
        }).WithMetadata(new WebsiteEndpoint());
        app.MapPost("/account/logout", async (HttpContext http, Microsoft.AspNetCore.Antiforgery.IAntiforgery anti) =>
        {
            if (!await anti.IsRequestValidAsync(http)) return Results.BadRequest() as IResult;
            return Results.SignOut(new AuthenticationProperties { RedirectUri = "/" }, [Session, Provider]);
        }).WithMetadata(new WebsiteEndpoint()).RequireAuthorization();
    }
}
