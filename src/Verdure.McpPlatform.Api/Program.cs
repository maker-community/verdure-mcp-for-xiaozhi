using Scalar.AspNetCore;
using Verdure.McpPlatform.Api.Apis;
using Verdure.McpPlatform.Api.Extensions;
using Verdure.McpPlatform.Api.Utils;

var builder = WebApplication.CreateBuilder(args);

// Add Aspire service defaults
builder.AddServiceDefaults();

// Add application services (includes authentication)
builder.AddApplicationServices();
builder.AddWebsite();

builder.Services.AddEndpointsApiExplorer();
builder.Services.AddOpenApi();

var app = builder.Build();

if (builder.Configuration["TrustedProxy"] is { Length: > 0 } proxy)
{
    var headers = new ForwardedHeadersOptions
    {
        ForwardedHeaders = Microsoft.AspNetCore.HttpOverrides.ForwardedHeaders.XForwardedFor
            | Microsoft.AspNetCore.HttpOverrides.ForwardedHeaders.XForwardedProto,
        ForwardLimit = 1
    };
    headers.KnownProxies.Add(System.Net.IPAddress.Parse(proxy));
    app.UseForwardedHeaders(headers);
}

// Log version information at startup
var logger = app.Services.GetRequiredService<ILogger<Program>>();
if (VersionHelpers.ApiDisplayVersion is string version)
{
    logger.LogInformation("Verdure MCP Platform API version: {Version}", version);
    if (VersionHelpers.RuntimeVersion is string runtimeVersion)
    {
        logger.LogInformation(".NET Runtime version: {RuntimeVersion}", runtimeVersion);
    }
}

// Configure the HTTP request pipeline
if (app.Environment.IsDevelopment())
{
    app.MapOpenApi();
    app.MapScalarApiReference();
}

// Apply database migrations
await app.ApplyDatabaseMigrations();

// Use CORS
app.UseCors();

app.UseHttpsRedirection();


app.UseAuthentication();
app.Use(async (ctx, next) =>
{
    if (ctx.GetEndpoint()?.Metadata.GetMetadata<SiteIdentity.WebsiteEndpoint>() != null)
    {
        ctx.Response.Headers.CacheControl = "private, no-store";
        ctx.Response.Headers["Referrer-Policy"] = "same-origin";
    }
    await next();
});
app.UseAuthorization();
app.UseAntiforgery();
app.MapStaticAssets();
app.MapWebsite();

// Map API endpoints with /api prefix
app.MapVersionApi();
app.MapUserApi();
app.MapXiaozhiMcpEndpointApi();
app.MapMcpServiceBindingApi();
app.MapMcpServiceConfigApi();

// Health check endpoint
app.MapGet("/api/health", () => Results.Ok(new { status = "healthy", timestamp = DateTime.UtcNow }))
    .WithName("HealthCheck")
    .WithTags("Health");


app.Run();
