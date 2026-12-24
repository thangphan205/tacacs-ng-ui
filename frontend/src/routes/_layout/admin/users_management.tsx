import { Badge, Container, Flex, Table } from "@chakra-ui/react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { useState } from "react"
import { FiUsers } from "react-icons/fi"
import { z } from "zod"

import { type UserPublic, UsersService } from "@/client"
import AddUser from "@/components/Admin/AddUser"
import { ListToolbar } from "@/components/Common/ListToolbar"
import { PageHeader } from "@/components/Common/PageHeader"
import { PageSizeSelect } from "@/components/Common/PageSizeSelect"
import { SearchBox } from "@/components/Common/SearchBox"
import { UserActionsMenu } from "@/components/Common/UserActionsMenu"
import PendingUsers from "@/components/Pending/PendingUsers"
import {
  PaginationItems,
  PaginationNextTrigger,
  PaginationPrevTrigger,
  PaginationRoot,
} from "@/components/ui/pagination.tsx"
import { formatDateTime } from "@/utils"

const usersSearchSchema = z.object({
  page: z.number().catch(1),
  search: z.string().optional(),
})

const DEFAULT_PER_PAGE = 5

function getUsersQueryOptions({
  page,
  search,
  perPage,
}: {
  page: number
  search?: string
  perPage: number
}) {
  return {
    queryFn: () =>
      UsersService.readUsers({
        skip: (page - 1) * perPage,
        limit: perPage,
        search,
      }),
    queryKey: ["users", { page, search, perPage }],
  }
}

export const Route = createFileRoute("/_layout/admin/users_management")({
  component: Admin,
  validateSearch: (search) => usersSearchSchema.parse(search),
})

function UsersTable() {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])
  const navigate = useNavigate({ from: Route.fullPath })
  const { page, search } = Route.useSearch()

  const [perPage, setPerPage] = useState(DEFAULT_PER_PAGE)

  const { data, isLoading, isPlaceholderData } = useQuery({
    ...getUsersQueryOptions({ page, search, perPage }),
    placeholderData: (prevData) => prevData,
  })

  const setPage = (page: number) => {
    navigate({
      to: "/admin/users_management",
      search: (prev) => ({ ...prev, page }),
    })
  }

  const users = data?.data ?? []
  const count = data?.count ?? 0

  if (isLoading) {
    return <PendingUsers />
  }

  return (
    <>
      <Table.Root size={{ base: "sm", md: "md" }} mt={2}>
        <Table.Header>
          <Table.Row>
            <Table.ColumnHeader w="sm">Full name</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Email</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Role</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Status</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Login Method</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Last Login</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Actions</Table.ColumnHeader>
          </Table.Row>
        </Table.Header>
        <Table.Body>
          {users?.map((user) => (
            <Table.Row key={user.id} opacity={isPlaceholderData ? 0.5 : 1}>
              <Table.Cell color={!user.full_name ? "gray" : "inherit"}>
                {user.full_name || "N/A"}
                {currentUser?.id === user.id && (
                  <Badge ml="1" colorScheme="teal">
                    You
                  </Badge>
                )}
              </Table.Cell>
              <Table.Cell truncate maxW="sm">
                {user.email}
              </Table.Cell>
              <Table.Cell>
                {user.is_superuser ? "Superuser" : "User"}
              </Table.Cell>
              <Table.Cell>
                <Flex align="center" gap={2}>
                  {user.is_active ? "Active" : "Inactive"}
                  {user.password_login_disabled && (
                    <Badge colorPalette="yellow" size="sm">
                      Password Login Disabled
                    </Badge>
                  )}
                </Flex>
              </Table.Cell>
              <Table.Cell>
                <Flex wrap="wrap" gap={1}>
                  {user.login_methods?.length
                    ? user.login_methods.map((method) => (
                        <Badge
                          key={method}
                          size="sm"
                          variant="subtle"
                          colorPalette="blue"
                        >
                          {method}
                        </Badge>
                      ))
                    : "None"}
                </Flex>
              </Table.Cell>
              <Table.Cell fontSize="sm" color="fg.muted">
                {user.last_login_at
                  ? formatDateTime(user.last_login_at, {
                      hour12: false,
                    })
                  : "Never"}
              </Table.Cell>
              <Table.Cell>
                <UserActionsMenu
                  user={user}
                  disabled={currentUser?.id === user.id}
                />
              </Table.Cell>
            </Table.Row>
          ))}
        </Table.Body>
      </Table.Root>
      <Flex justifyContent="space-between" align="center" mt={4}>
        <PageSizeSelect
          value={perPage}
          onChange={(n) => {
            setPerPage(n)
            setPage(1)
          }}
        />
        <PaginationRoot
          count={count}
          pageSize={perPage}
          onPageChange={({ page }) => setPage(page)}
        >
          <Flex>
            <PaginationPrevTrigger />
            <PaginationItems />
            <PaginationNextTrigger />
          </Flex>
        </PaginationRoot>
      </Flex>
    </>
  )
}

function Admin() {
  const navigate = useNavigate({ from: Route.fullPath })
  const { search } = Route.useSearch()

  const handleSearch = (val: string) => {
    navigate({
      to: "/admin/users_management",
      search: (prev) => ({ ...prev, page: 1, search: val || undefined }),
    })
  }

  return (
    <Container maxW="full">
      <PageHeader
        title="Users Management"
        description="Accounts that sign in to this web UI. Users for network devices are under AAA Config → Users."
        icon={FiUsers}
      />
      <ListToolbar actions={<AddUser />}>
        <SearchBox
          initialValue={search}
          onSearch={handleSearch}
          placeholder="Search by name, email..."
        />
      </ListToolbar>
      <UsersTable />
    </Container>
  )
}
