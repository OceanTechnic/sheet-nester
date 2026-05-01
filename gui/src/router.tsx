import {Link, Outlet, createRootRoute, createRoute, createRouter} from '@tanstack/react-router'
import {
    AppShell,
    Badge,
    Box,
    Button,
    Card,
    Container,
    FileInput,
    Group,
    Loader,
    NavLink,
    NumberInput,
    Paper,
    ScrollArea,
    Select,
    SimpleGrid,
    Stack,
    Table,
    Text,
    TextInput,
    Textarea,
    Title,
} from '@mantine/core'
import {useMemo, useState} from 'react'
import {
    AppStateProvider,
    formatDate,
    formatMoney,
    statusLabel,
    useAppState,
} from './lib/app-context'

function RootLayout() {
    return (
        <AppStateProvider>
            <WorkspaceShell/>
        </AppStateProvider>
    )
}

function WorkspaceShell() {
    const {loading, error, setError, refreshAll} = useAppState()

    return (
        <AppShell
            padding="lg"
            px={0}
            navbar={{
                width: 280,
                breakpoint: 'md',
            }}
        >
            <AppShell.Navbar p="md" px={0}>
                <Stack justify="space-between" h="100%">
                    <Stack gap="md">
                        <Stack gap="xs" px={"lg"}>
                            <Text size="sm" c="dimmed">
                                CAM pracovisko
                            </Text>
                            <Title order={3}>SheetNest</Title>
                            <Text size="sm" c="dimmed" mt="xs">
                                Evidencia dielov, plechov a nesting jobov.
                            </Text>
                        </Stack>

                        <Stack gap="xs" px={0} mx={0}>
                            <MantineRouteLink to="/" label="Prehlad"/>
                            <MantineRouteLink to="/parts" label="Knihovna dielov"/>
                            <MantineRouteLink to="/sheets" label="Plechy"/>
                            <MantineRouteLink to="/jobs" label="Nesting"/>
                        </Stack>
                    </Stack>

                    <Button variant="default" onClick={() => void refreshAll()}>
                        Obnovit data
                    </Button>
                </Stack>
            </AppShell.Navbar>

            <AppShell.Main>
                <Container size="xl" px={0}>
                    <Group justify="space-between" align="flex-start" mb="lg">
                        <div>
                            <Text size="sm" c="dimmed">
                                Laserove planovanie
                            </Text>
                            <Title order={1}>Nesting plechov pre vyrobu</Title>
                        </div>
                        {error ? (
                            <Badge color="red" variant="light" size="lg" style={{cursor: 'pointer'}}
                                   onClick={() => setError(null)}>
                                {error}
                            </Badge>
                        ) : (
                            <Badge variant="light" size="lg">
                                Backend online
                            </Badge>
                        )}
                    </Group>

                    {loading ? (
                        <Box py={80} style={{display: 'grid', placeItems: 'center'}}>
                            <Loader/>
                        </Box>
                    ) : (
                        <Outlet/>
                    )}
                </Container>
            </AppShell.Main>
        </AppShell>
    )
}

function DashboardPage() {
    const {parts, sheets, jobs} = useAppState()
    const completedJobs = jobs.filter((job) => job.status === 'completed')
    const latestJob = jobs[0] ?? null
    const averageUse = completedJobs.length
        ? completedJobs.reduce((sum, job) => sum + (job.metrics?.used_percent ?? 0), 0) / completedJobs.length
        : 0

    return (
        <Stack gap="lg">
            <SimpleGrid cols={{base: 2, lg: 4}}>
                <MetricCard label="Diely v kniznici" value={String(parts.length)} note="Aktivne DXF polozky"/>
                <MetricCard label="Plechy" value={String(sheets.length)} note="Definovane rozmery a ceny"/>
                <MetricCard label="Joby" value={String(jobs.length)} note="Historia a rozpracovane ulohy"/>
                <MetricCard label="Priemerne vyuzitie" value={`${averageUse.toFixed(1)} %`}
                            note="Z dokonceneho nestingu"/>
            </SimpleGrid>

            <SimpleGrid cols={{base: 1, xl: 3}} spacing="lg">
                <Paper withBorder radius="md" p="lg">
                    <Text size="sm" c="dimmed">Workflow</Text>
                    <Title order={3}>Od uploadu po vysledny layout</Title>
                    <Stack gap="sm" mt="md">
                        <Group align="flex-start" wrap="nowrap"><Badge variant="light">01</Badge><Text>Nahrajte diel do
                            kniznice a skontrolujte thumbnail.</Text></Group>
                        <Group align="flex-start" wrap="nowrap"><Badge variant="light">02</Badge><Text>Vytvorte plech so
                            spravnym materialom, hrubkou a cenou.</Text></Group>
                        <Group align="flex-start" wrap="nowrap"><Badge variant="light">03</Badge><Text>Spustite job a
                            sledujte vyuzitie, odpad a export vysledneho DXF.</Text></Group>
                    </Stack>
                </Paper>

                <Paper withBorder radius="md" p="lg">
                    <Text size="sm" c="dimmed">Posledny job</Text>
                    <Title order={3}>{latestJob ? statusLabel(latestJob.status) : 'Zatial bez jobu'}</Title>
                    <Text c="dimmed" mt="xs">
                        {latestJob ? latestJob.message : 'Po spusteni nestingu sa tu objavi stav a metriky.'}
                    </Text>
                    {latestJob && (latestJob.status === 'queued' || latestJob.status === 'running') ? (
                        <Text size="sm" mt="sm">
                            Postup: {latestJob.progress_percent.toFixed(1)} % ({latestJob.progress_current}/{latestJob.progress_total})
                        </Text>
                    ) : null}
                    {latestJob?.metrics ? (
                        <SimpleGrid cols={2} mt="lg">
                            <MetricInline label="Vyuzitie" value={`${latestJob.metrics.used_percent} %`}/>
                            <MetricInline label="Odpad" value={`${latestJob.metrics.waste_percent} %`}/>
                            <MetricInline label="Cena materialu" value={formatMoney(latestJob.metrics.used_cost)}/>
                            <MetricInline label="Cena odpadu" value={formatMoney(latestJob.metrics.waste_cost)}/>
                        </SimpleGrid>
                    ) : null}
                </Paper>

                <Paper withBorder radius="md" p="lg">
                    <Text size="sm" c="dimmed">Vizualny anchor</Text>
                    <Title order={3}>Aktivny nesting</Title>
                    <Paper withBorder radius="md" p="md" mt="md">
                        <Box mih={230} style={{display: 'grid', placeItems: 'center'}}>
                            {latestJob?.preview_url ? (
                                <img src={latestJob.preview_url} alt="Preview jobu"
                                     style={{width: '100%', maxHeight: 220, objectFit: 'contain'}}/>
                            ) : (
                                <Text c="dimmed">Preview sa zobrazi po dokonceni jobu.</Text>
                            )}
                        </Box>
                    </Paper>
                </Paper>
            </SimpleGrid>
        </Stack>
    )
}

function PartsPage() {
    const {parts, createPart, deletePart, setError} = useAppState()
    const [selectedPartId, setSelectedPartId] = useState<string | null>(parts[0]?.id ?? null)
    const [submitting, setSubmitting] = useState(false)
    const [draft, setDraft] = useState({
        name: '',
        material: '',
        thickness: 1,
        quantity: 1,
        description: '',
        file: null as File | null,
    })

    const selectedPart = useMemo(
        () => parts.find((part) => part.id === selectedPartId) ?? parts[0] ?? null,
        [parts, selectedPartId],
    )

    async function handleCreatePart() {
        setSubmitting(true)
        setError(null)
        try {
            const created = await createPart(draft)
            setSelectedPartId(created.id)
            setDraft({
                name: '',
                material: '',
                thickness: 1,
                quantity: 1,
                description: '',
                file: null,
            })
        } catch (requestError) {
            setError(requestError instanceof Error ? requestError.message : 'Ulozenie dielu zlyhalo.')
        } finally {
            setSubmitting(false)
        }
    }

    function updatePartDraftText(field: 'name' | 'material' | 'description', value: string) {
        setDraft((current) => ({...current, [field]: value}))
    }

    return (
        <SimpleGrid cols={{base: 1, xl: 12}} spacing="lg">
            <Paper withBorder radius="md" p="lg" style={{gridColumn: 'span 8'}}>
                <Group justify="space-between" mb="md">
                    <div>
                        <Text size="sm" c="dimmed">Knihovna dielov</Text>
                        <Title order={2}>Tabulka dielov s thumbnailmi</Title>
                    </div>
                    <Badge variant="light">{parts.length} poloziek</Badge>
                </Group>

                <ScrollArea>
                    <Table highlightOnHover>
                        <Table.Thead>
                            <Table.Tr>
                                <Table.Th>Nahlad</Table.Th>
                                <Table.Th>Nazov</Table.Th>
                                <Table.Th>Material</Table.Th>
                                <Table.Th>Hrubka</Table.Th>
                                <Table.Th>Rozmer</Table.Th>
                                <Table.Th>Plocha</Table.Th>
                                <Table.Th>Akcie</Table.Th>
                            </Table.Tr>
                        </Table.Thead>
                        <Table.Tbody>
                            {parts.map((part) => (
                                <Table.Tr
                                    key={part.id}
                                    style={part.id === selectedPart?.id ? {backgroundColor: 'var(--mantine-primary-color-light-hover)'} : undefined}
                                    onClick={() => setSelectedPartId(part.id)}
                                >
                                    <Table.Td>
                                        <Paper withBorder radius="sm" p="xs" w={88} h={72}>
                                            {part.svg_preview_url ? (
                                                <img src={part.svg_preview_url} alt={part.name}
                                                     style={{width: '100%', height: '100%', objectFit: 'contain'}}/>
                                            ) : (
                                                <Box style={{
                                                    display: 'grid',
                                                    placeItems: 'center',
                                                    width: '100%',
                                                    height: '100%'
                                                }}>
                                                    <Text size="xs">DXF</Text>
                                                </Box>
                                            )}
                                        </Paper>
                                    </Table.Td>
                                    <Table.Td>
                                        <Text fw={600}>{part.name}</Text>
                                        <Text size="xs" c="dimmed">{part.dxf_file_name}</Text>
                                    </Table.Td>
                                    <Table.Td>{part.material}</Table.Td>
                                    <Table.Td>{part.thickness} mm</Table.Td>
                                    <Table.Td>{part.width?.toFixed(1) ?? '-'} x {part.height?.toFixed(1) ?? '-'} mm</Table.Td>
                                    <Table.Td>{part.area?.toFixed(1) ?? '-'}</Table.Td>
                                    <Table.Td>
                                        <Group gap="xs">
                                            <Button component="a" href={part.dxf_download_url} size="compact-sm"
                                                    variant="light">
                                                DXF
                                            </Button>
                                            <Button
                                                size="compact-sm"
                                                variant="light"
                                                color="red"
                                                onClick={(event) => {
                                                    event.stopPropagation()
                                                    void deletePart(part.id)
                                                }}
                                            >
                                                Zmazat
                                            </Button>
                                        </Group>
                                    </Table.Td>
                                </Table.Tr>
                            ))}
                        </Table.Tbody>
                    </Table>
                </ScrollArea>
            </Paper>

            <Stack gap="lg" style={{gridColumn: 'span 4'}}>
                <Paper withBorder radius="md" p="lg">
                    <Text size="sm" c="dimmed">Vybrany diel</Text>
                    <Title order={3}>{selectedPart?.name ?? 'Bez vyberu'}</Title>
                    <Paper withBorder radius="md" p="md" mt="md">
                        <Box mih={260} style={{display: 'grid', placeItems: 'center'}}>
                            {selectedPart?.svg_preview_url ? (
                                <img src={selectedPart.svg_preview_url} alt={selectedPart.name}
                                     style={{width: '100%', maxHeight: 240, objectFit: 'contain'}}/>
                            ) : (
                                <Text c="dimmed">Thumbnail nie je k dispozicii.</Text>
                            )}
                        </Box>
                    </Paper>
                    {selectedPart ? (
                        <Stack gap={6} mt="md">
                            <Text size="sm" c="dimmed">Material: {selectedPart.material}</Text>
                            <Text size="sm" c="dimmed">Hrubka: {selectedPart.thickness} mm</Text>
                            <Text size="sm" c="dimmed">Mnozstvo: {selectedPart.quantity}</Text>
                            <Text size="sm" c="dimmed">Aktualizovane: {formatDate(selectedPart.updated_at)}</Text>
                        </Stack>
                    ) : null}
                </Paper>

                <Paper withBorder radius="md" p="lg">
                    <Text size="sm" c="dimmed">Novy diel</Text>
                    <Title order={3}>Upload DXF</Title>
                    <Stack mt="md">
                        <TextInput
                            label="Nazov dielu"
                            value={draft.name}
                            onChange={(event) => {
                                const value = event.currentTarget.value
                                updatePartDraftText('name', value)
                            }}
                        />
                        <SimpleGrid cols={2}>
                            <TextInput
                                label="Material"
                                value={draft.material}
                                onChange={(event) => {
                                    const value = event.currentTarget.value
                                    updatePartDraftText('material', value)
                                }}
                            />
                            <NumberInput label="Hrubka [mm]" min={0.1} value={draft.thickness}
                                         onChange={(value) => setDraft((current) => ({
                                             ...current,
                                             thickness: Number(value) || 1
                                         }))}/>
                        </SimpleGrid>
                        <SimpleGrid cols={2}>
                            <NumberInput label="Pocet kusov" min={1} value={draft.quantity}
                                         onChange={(value) => setDraft((current) => ({
                                             ...current,
                                             quantity: Number(value) || 1
                                         }))}/>
                            <FileInput label="DXF subor" accept=".dxf" value={draft.file}
                                       onChange={(value) => setDraft((current) => ({...current, file: value}))}/>
                        </SimpleGrid>
                        <Textarea
                            label="Popis"
                            minRows={3}
                            value={draft.description}
                            onChange={(event) => {
                                const value = event.currentTarget.value
                                updatePartDraftText('description', value)
                            }}
                        />
                        <Button loading={submitting} onClick={handleCreatePart}>Pridat do kniznice</Button>
                    </Stack>
                </Paper>
            </Stack>
        </SimpleGrid>
    )
}

function SheetsPage() {
    const {sheets, createSheet, deleteSheet, setError} = useAppState()
    const [submitting, setSubmitting] = useState(false)
    const [draft, setDraft] = useState({
        name: '',
        material: '',
        thickness: 1,
        width: 1000,
        height: 2000,
        cost: 100,
    })

    async function handleCreateSheet() {
        setSubmitting(true)
        setError(null)
        try {
            await createSheet(draft)
            setDraft({
                name: '',
                material: '',
                thickness: 1,
                width: 1000,
                height: 2000,
                cost: 100,
            })
        } catch (requestError) {
            setError(requestError instanceof Error ? requestError.message : 'Ulozenie plechu zlyhalo.')
        } finally {
            setSubmitting(false)
        }
    }

    function updateSheetDraftText(field: 'name' | 'material', value: string) {
        setDraft((current) => ({...current, [field]: value}))
    }

    return (
        <SimpleGrid cols={{base: 1, xl: 12}} spacing="lg">
            <Paper withBorder radius="md" p="lg" style={{gridColumn: 'span 7'}}>
                <Text size="sm" c="dimmed">Databaza plechov</Text>
                <Title order={2}>Plechy pre nesting</Title>
                <ScrollArea mt="md">
                    <Table highlightOnHover>
                        <Table.Thead>
                            <Table.Tr>
                                <Table.Th>Nazov</Table.Th>
                                <Table.Th>Material</Table.Th>
                                <Table.Th>Hrubka</Table.Th>
                                <Table.Th>Rozmer</Table.Th>
                                <Table.Th>Cena</Table.Th>
                                <Table.Th>Akcie</Table.Th>
                            </Table.Tr>
                        </Table.Thead>
                        <Table.Tbody>
                            {sheets.map((sheet) => (
                                <Table.Tr key={sheet.id}>
                                    <Table.Td>{sheet.name}</Table.Td>
                                    <Table.Td>{sheet.material}</Table.Td>
                                    <Table.Td>{sheet.thickness} mm</Table.Td>
                                    <Table.Td>{sheet.width} x {sheet.height} mm</Table.Td>
                                    <Table.Td>{formatMoney(sheet.cost)}</Table.Td>
                                    <Table.Td>
                                        <Button variant="light" color="red" size="compact-sm"
                                                onClick={() => void deleteSheet(sheet.id)}>
                                            Zmazat
                                        </Button>
                                    </Table.Td>
                                </Table.Tr>
                            ))}
                        </Table.Tbody>
                    </Table>
                </ScrollArea>
            </Paper>

            <Paper withBorder radius="md" p="lg" style={{gridColumn: 'span 5'}}>
                <Text size="sm" c="dimmed">Novy plech</Text>
                <Title order={2}>Definicia formatu a ceny</Title>
                <Stack mt="md">
                    <TextInput
                        label="Nazov plechu"
                        value={draft.name}
                        onChange={(event) => {
                            const value = event.currentTarget.value
                            updateSheetDraftText('name', value)
                        }}
                    />
                    <SimpleGrid cols={2}>
                        <TextInput
                            label="Material"
                            value={draft.material}
                            onChange={(event) => {
                                const value = event.currentTarget.value
                                updateSheetDraftText('material', value)
                            }}
                        />
                        <NumberInput label="Hrubka [mm]" min={0.1} value={draft.thickness}
                                     onChange={(value) => setDraft((current) => ({
                                         ...current,
                                         thickness: Number(value) || 1
                                     }))}/>
                    </SimpleGrid>
                    <SimpleGrid cols={3}>
                        <NumberInput label="Sirka [mm]" min={1} value={draft.width}
                                     onChange={(value) => setDraft((current) => ({
                                         ...current,
                                         width: Number(value) || 1000
                                     }))}/>
                        <NumberInput label="Vyska [mm]" min={1} value={draft.height}
                                     onChange={(value) => setDraft((current) => ({
                                         ...current,
                                         height: Number(value) || 2000
                                     }))}/>
                        <NumberInput label="Cena [EUR]" min={0} value={draft.cost}
                                     onChange={(value) => setDraft((current) => ({
                                         ...current,
                                         cost: Number(value) || 0
                                     }))}/>
                    </SimpleGrid>
                    <Button loading={submitting} onClick={handleCreateSheet}>Ulozit plech</Button>
                </Stack>
            </Paper>
        </SimpleGrid>
    )
}

function JobsPage() {
    const {jobs, sheets, parts, createJob, setError} = useAppState()
    const [selectedSheetId, setSelectedSheetId] = useState<string | null>(sheets[0]?.id ?? null)
    const [selectedJobId, setSelectedJobId] = useState<string | null>(jobs[0]?.id ?? null)
    const [submitting, setSubmitting] = useState(false)
    const [items, setItems] = useState([{partId: '', quantity: 1}])

    const selectedJob = useMemo(
        () => jobs.find((job) => job.id === selectedJobId) ?? jobs[0] ?? null,
        [jobs, selectedJobId],
    )

    async function handleCreateJob() {
        const filteredItems = items.filter((item) => item.partId)
        if (!selectedSheetId) {
            setError('Vyberte plech.')
            return
        }
        if (!filteredItems.length) {
            setError('Vyberte aspon jeden diel.')
            return
        }
        setSubmitting(true)
        setError(null)
        try {
            const created = await createJob(selectedSheetId, filteredItems)
            setSelectedJobId(created.id)
        } catch (requestError) {
            setError(requestError instanceof Error ? requestError.message : 'Spustenie jobu zlyhalo.')
        } finally {
            setSubmitting(false)
        }
    }

    return (
        <SimpleGrid cols={{base: 1, xl: 12}} spacing="lg">
            <Stack gap="lg" style={{gridColumn: 'span 4'}}>
                <Paper withBorder radius="md" p="lg">
                    <Text size="sm" c="dimmed">Spustenie jobu</Text>
                    <Title order={2}>Nastavenie nestingu</Title>
                    <Stack mt="md">
                        <Select
                            label="Plech"
                            placeholder="Vyberte plech"
                            value={selectedSheetId}
                            onChange={setSelectedSheetId}
                            data={sheets.map((sheet) => ({
                                value: sheet.id,
                                label: `${sheet.name} | ${sheet.material} | ${sheet.thickness} mm`,
                            }))}
                        />
                        {items.map((item, index) => (
                            <Group key={index} grow align="flex-end">
                                <Select
                                    label={`Diel ${index + 1}`}
                                    placeholder="Vyberte diel"
                                    value={item.partId}
                                    onChange={(value) =>
                                        setItems((current) =>
                                            current.map((row, rowIndex) =>
                                                rowIndex === index ? {...row, partId: value ?? ''} : row,
                                            ),
                                        )
                                    }
                                    data={parts.map((part) => ({
                                        value: part.id,
                                        label: `${part.name} | ${part.material} | ${part.thickness} mm`,
                                    }))}
                                />
                                <NumberInput
                                    label="Pocet"
                                    min={1}
                                    value={item.quantity}
                                    onChange={(value) =>
                                        setItems((current) =>
                                            current.map((row, rowIndex) =>
                                                rowIndex === index ? {...row, quantity: Number(value) || 1} : row,
                                            ),
                                        )
                                    }
                                />
                                <Button
                                    variant="light"
                                    color="gray"
                                    onClick={() =>
                                        setItems((current) =>
                                            current.length === 1
                                                ? [{partId: '', quantity: 1}]
                                                : current.filter((_, rowIndex) => rowIndex !== index),
                                        )
                                    }
                                >
                                    X
                                </Button>
                            </Group>
                        ))}
                        <Button variant="default"
                                onClick={() => setItems((current) => [...current, {partId: '', quantity: 1}])}>
                            Pridat diel
                        </Button>
                        <Button loading={submitting} onClick={handleCreateJob}>
                            Spustit nesting
                        </Button>
                    </Stack>
                </Paper>

                <Paper withBorder radius="md" p="lg">
                    <Text size="sm" c="dimmed">Historia jobov</Text>
                    <Title order={3}>Posledne vypocty</Title>
                    <Stack mt="md" gap="sm">
                        {jobs.map((job) => (
                            <Button
                                key={job.id}
                                variant={selectedJob?.id === job.id ? 'filled' : 'default'}
                                onClick={() => setSelectedJobId(job.id)}
                                justify="space-between"
                                fullWidth
                            >
                                <span>
                                    {statusLabel(job.status)}
                                    {(job.status === 'queued' || job.status === 'running') && job.progress_total > 0
                                        ? ` ${job.progress_percent.toFixed(0)}%`
                                        : ''}
                                </span>
                                <span>{formatDate(job.created_at)}</span>
                            </Button>
                        ))}
                    </Stack>
                </Paper>
            </Stack>

            <Paper withBorder radius="md" p="lg" style={{gridColumn: 'span 8'}}>
                <Group justify="space-between" mb="md">
                    <div>
                        <Text size="sm" c="dimmed">Vysledok jobu</Text>
                        <Title order={2}>Layout, vyuzitie a export</Title>
                    </div>
                    {selectedJob ? (
                        <Badge
                            color={selectedJob.status === 'completed' ? 'green' : selectedJob.status === 'failed' ? 'red' : 'yellow'}
                            variant="light">
                            {statusLabel(selectedJob.status)}
                        </Badge>
                    ) : null}
                </Group>

                {selectedJob ? (
                    <Stack gap="lg">
                        {(selectedJob.status === 'queued' || selectedJob.status === 'running') ? (
                            <Paper withBorder radius="md" p="md">
                                <Text fw={600}>Priebeh vypoctu</Text>
                                <Text size="sm" c="dimmed" mt={4}>
                                    {selectedJob.message}
                                </Text>
                                <Text size="sm" mt="sm">
                                    {selectedJob.progress_percent.toFixed(1)} % | {selectedJob.progress_current}/{selectedJob.progress_total} instancii
                                </Text>
                            </Paper>
                        ) : null}
                        <SimpleGrid cols={{base: 2, xl: 4}}>
                            <MetricCard label="Vyuzitie"
                                        value={selectedJob.metrics ? `${selectedJob.metrics.used_percent} %` : '-'}
                                        note="Pomer vyuziteho plechu"/>
                            <MetricCard label="Odpad"
                                        value={selectedJob.metrics ? `${selectedJob.metrics.waste_percent} %` : '-'}
                                        note="Nevyuzity material"/>
                            <MetricCard label="Cena materialu"
                                        value={selectedJob.metrics ? formatMoney(selectedJob.metrics.used_cost) : '-'}
                                        note="Pomerna cena dielov"/>
                            <MetricCard label="Cena odpadu"
                                        value={selectedJob.metrics ? formatMoney(selectedJob.metrics.waste_cost) : '-'}
                                        note="Pomerna strata"/>
                        </SimpleGrid>

                        <Paper withBorder radius="md" p="md">
                            <Box mih={460} style={{display: 'grid', placeItems: 'center'}}>
                                {selectedJob.preview_url ? (
                                    <img src={selectedJob.preview_url} alt="Nahlad nestingu"
                                         style={{width: '100%', maxHeight: 440, objectFit: 'contain'}}/>
                                ) : (
                                    <Text c="dimmed">Preview sa zobrazi po dokonceni vypoctu.</Text>
                                )}
                            </Box>
                        </Paper>

                        <Group justify="space-between">
                            <Text size="sm" c="dimmed">
                                Vytvorene: {formatDate(selectedJob.created_at)} |
                                Dokoncene: {formatDate(selectedJob.finished_at)}
                            </Text>
                            {selectedJob.dxf_output_url ? (
                                <Button component="a" href={selectedJob.dxf_output_url}>
                                    Stiahnut vysledny DXF
                                </Button>
                            ) : null}
                        </Group>

                        <ScrollArea>
                            <Table highlightOnHover>
                                <Table.Thead>
                                    <Table.Tr>
                                        <Table.Th>Diel</Table.Th>
                                        <Table.Th>Rotacia</Table.Th>
                                        <Table.Th>X</Table.Th>
                                        <Table.Th>Y</Table.Th>
                                        <Table.Th>Plocha</Table.Th>
                                        <Table.Th>Cena</Table.Th>
                                    </Table.Tr>
                                </Table.Thead>
                                <Table.Tbody>
                                    {selectedJob.placements.map((placement) => (
                                        <Table.Tr key={`${placement.part_id}-${placement.instance_index}`}>
                                            <Table.Td>{placement.part_name} #{placement.instance_index}</Table.Td>
                                            <Table.Td>{placement.rotation_deg}°</Table.Td>
                                            <Table.Td>{placement.x}</Table.Td>
                                            <Table.Td>{placement.y}</Table.Td>
                                            <Table.Td>{placement.area}</Table.Td>
                                            <Table.Td>{formatMoney(placement.part_cost)}</Table.Td>
                                        </Table.Tr>
                                    ))}
                                </Table.Tbody>
                            </Table>
                        </ScrollArea>
                    </Stack>
                ) : (
                    <Box py={80} style={{display: 'grid', placeItems: 'center'}}>
                        <Text c="dimmed">Zatial neexistuje ziadny job.</Text>
                    </Box>
                )}
            </Paper>
        </SimpleGrid>
    )
}

function MetricCard({label, value, note}: { label: string; value: string; note: string }) {
    return (
        <Card withBorder radius="md" padding="lg">
            <Text size="sm" c="dimmed">{label}</Text>
            <Text className="metric-value">{value}</Text>
            <Text size="sm" c="dimmed">{note}</Text>
        </Card>
    )
}

function MetricInline({label, value}: { label: string; value: string }) {
    return (
        <Box py="sm">
            <Text size="xs" c="dimmed">{label}</Text>
            <Text fw={700}>{value}</Text>
        </Box>
    )
}

function MantineRouteLink({to, label}: { to: string; label: string }) {
    return (
        <Link to={to} style={{textDecoration: 'none', color: 'inherit'}}>
            {({isActive}) => (
                <NavLink
                    component="div"
                    active={isActive}
                    label={label}
                    variant={isActive ? 'filled' : 'light'}
                />
            )}
        </Link>
    )
}

const rootRoute = createRootRoute({
    component: RootLayout,
})

const dashboardRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/',
    component: DashboardPage,
})

const partsRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/parts',
    component: PartsPage,
})

const sheetsRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/sheets',
    component: SheetsPage,
})

const jobsRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/jobs',
    component: JobsPage,
})

const routeTree = rootRoute.addChildren([dashboardRoute, partsRoute, sheetsRoute, jobsRoute])

export const router = createRouter({routeTree})

declare module '@tanstack/react-router' {
    interface Register {
        router: typeof router
    }
}
