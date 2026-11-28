        // ═══════════════════════════════════════════════
        // PegaProx - Networking
        // Cluster-wide network overview with VM mapping
        // ═══════════════════════════════════════════════
        function NetworkTab({ clusterId, addToast }) {
            const { t } = useTranslation();
            const { getAuthHeaders } = useAuth();
            const [loading, setLoading] = useState(true);
            const [networks, setNetworks] = useState([]);
            const [expandedBridges, setExpandedBridges] = useState({});

            const authFetch = async (url, opts = {}) => {
                try {
                    return await fetch(url, { ...opts, credentials: 'include', headers: { ...opts.headers, ...getAuthHeaders() } });
                } catch { return null; }
            };

            // LW Nov 2026 - only the latest load may fill the tab: an answer that comes in after
            // a cluster switch or a newer refresh is dropped
            const loadSeq = useRef(0);

            // load networks for this cluster
            const fetchNetworks = async () => {
                const seq = ++loadSeq.current;
                const stale = () => seq !== loadSeq.current;
                setLoading(true);
                try {
                    const resp = await authFetch(`${API_URL}/clusters/${clusterId}/networks`);
                    if (stale()) return;
                    if (resp && resp.ok) {
                        const data = await resp.json();
                        if (stale()) return;
                        // LW Nov 2026 - an XCP-ng pool used to answer the bare list, take either
                        const list = Array.isArray(data) ? data : (data?.networks || []);
                        setNetworks(list);
                    } else {
                        // endpoint returned error - show empty state
                        setNetworks([]);
                    }
                } catch (err) {
                    if (stale()) return;
                    console.error('fetch networks:', err);
                    setNetworks([]);
                }
                setLoading(false);
            };

            useEffect(() => {
                if (clusterId) fetchNetworks();
                return () => { setNetworks([]); };
            }, [clusterId]);

            // LW: status dot for VM list
            const statusDot = (status) => {
                const color = status === 'running' ? '#60b515' : status === 'stopped' ? 'var(--corp-text-muted)' : '#efc006';
                return <span className="inline-block w-2 h-2 rounded-full mr-1.5" style={{background: color}} />;
            };

            if (loading) {
                return (
                    <div className="flex items-center justify-center py-20">
                        <Icons.RotateCw className="w-6 h-6 animate-spin" />
                        <span className="ml-3 text-gray-400">{t('loading')}...</span>
                    </div>
                );
            }

            if (!networks.length) {
                return (
                    <div className="flex flex-col items-center justify-center py-20 text-gray-500">
                        <Icons.Network className="w-10 h-10 mb-3 opacity-40" />
                        <span>{t('noNetworkData')}</span>
                    </div>
                );
            }

            return (
                <div className="space-y-4">
                    <div className="flex items-center justify-between">
                        <h3 className="text-lg font-semibold text-white flex items-center gap-2">
                            <Icons.Network className="w-5 h-5 text-proxmox-orange" />
                            {t('networkOverview')}
                        </h3>
                        <button onClick={fetchNetworks} className="p-2 rounded-lg bg-proxmox-dark hover:bg-proxmox-hover text-gray-400 hover:text-white transition-colors">
                            <Icons.RotateCw className="w-4 h-4" />
                        </button>
                    </div>

                    <div className="grid gap-3">
                        {networks.map(net => {
                            const expanded = expandedBridges[net.name];
                            const vmCount = net.vms?.length || 0;
                            return (
                                <div key={net.name} className="bg-proxmox-dark rounded-lg border border-proxmox-border overflow-hidden">
                                    <div
                                        className="flex items-center justify-between p-3 cursor-pointer hover:bg-proxmox-hover transition-colors"
                                        onClick={() => setExpandedBridges(prev => ({...prev, [net.name]: !prev[net.name]}))}
                                    >
                                        <div className="flex items-center gap-3">
                                            <Icons.Network className={`w-5 h-5 ${net.active ? 'text-blue-400' : 'text-gray-600'}`} />
                                            <div>
                                                <span className="font-medium text-white">{net.name}</span>
                                                {net.cidr && <span className="ml-2 text-sm text-gray-400">{net.cidr}</span>}
                                                {net.comments && <span className="ml-2 text-sm text-gray-500">— {net.comments}</span>}
                                            </div>
                                        </div>
                                        <div className="flex items-center gap-3">
                                            <span className="text-sm text-gray-400">
                                                {vmCount} {vmCount === 1 ? 'VM' : 'VMs'}
                                            </span>
                                            <span className="text-xs text-gray-500">{net.nodes?.join(', ')}</span>
                                            <Icons.ChevronDown className={`w-4 h-4 text-gray-500 transition-transform ${expanded ? 'rotate-180' : ''}`} />
                                        </div>
                                    </div>

                                    {expanded && (
                                        <div className="border-t border-proxmox-border">
                                            {net.bridge_ports && (
                                                <div className="px-4 py-2 text-sm">
                                                    <span className="text-gray-500">{t('bridgePorts')}:</span>
                                                    <span className="ml-2 text-gray-300">{net.bridge_ports}</span>
                                                </div>
                                            )}
                                            {vmCount > 0 ? (
                                                <table className="w-full text-sm">
                                                    <thead>
                                                        <tr className="border-b border-proxmox-border">
                                                            <th className="text-left px-4 py-2 text-gray-400 font-medium">{t('name')}</th>
                                                            <th className="text-left px-4 py-2 text-gray-400 font-medium">VMID</th>
                                                            <th className="text-left px-4 py-2 text-gray-400 font-medium">{t('status')}</th>
                                                            <th className="text-left px-4 py-2 text-gray-400 font-medium">{t('node')}</th>
                                                            <th className="text-left px-4 py-2 text-gray-400 font-medium">Interface</th>
                                                        </tr>
                                                    </thead>
                                                    <tbody>
                                                        {net.vms.map((vm, i) => (
                                                            <tr key={`${vm.vmid}-${vm.iface}-${i}`} className="border-b border-proxmox-border/50 hover:bg-proxmox-hover/50">
                                                                <td className="px-4 py-1.5 text-white">{vm.name || '-'}</td>
                                                                <td className="px-4 py-1.5 text-gray-300">{vm.vmid}</td>
                                                                <td className="px-4 py-1.5">
                                                                    {statusDot(vm.status)}
                                                                    <span className="text-gray-300">{vm.status}</span>
                                                                </td>
                                                                <td className="px-4 py-1.5 text-gray-400">{vm.node}</td>
                                                                <td className="px-4 py-1.5 text-gray-500">{vm.iface}</td>
                                                            </tr>
                                                        ))}
                                                    </tbody>
                                                </table>
                                            ) : (
                                                <div className="px-4 py-3 text-gray-500 text-sm">{t('noVmsOnBridge')}</div>
                                            )}
                                        </div>
                                    )}
                                </div>
                            );
                        })}
                    </div>
                </div>
            );
        }
